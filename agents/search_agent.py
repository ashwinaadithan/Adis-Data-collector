"""
SearchAgent: Discovers data sources using Tavily with fallbacks
"""
import asyncio
from typing import Any, Dict, List
from datetime import datetime
from tavily import TavilyClient
import httpx
from core.agent_base import BaseAgent
from graph.state import AgentState, CandidateSource
from config.settings import get_settings
from utils.logger import get_logger
from utils.retry import retry_with_backoff
from db.neon_client import save_sources

logger = get_logger(__name__)
settings = get_settings()


class SearchAgent(BaseAgent):
    """
    Discovers candidate sources using Tavily API
    Implements fallbacks: Tavily → Dataset registries
    """
    
    def __init__(self):
        super().__init__("SearchAgent")
        try:
            self.tavily_client = TavilyClient(api_key=settings.tavily_api_key)
        except:
            self.tavily_client = None
            logger.warning("tavily_client_not_initialized")
    
    async def reason(self, state: AgentState) -> Dict[str, Any]:
        """Determine search strategy"""
        
        query = state.intent.query
        max_sources = state.intent.max_sources
        
        return {
            "reasoning": f"Search for '{query}' with max {max_sources} sources",
            "query": query,
            "max_sources": max_sources,
        }
    
    async def act(self, state: AgentState, thought: Dict[str, Any]) -> Any:
        """Execute search"""
        
        query = thought["query"]
        max_sources = thought["max_sources"]
        
        # Try Tavily first (if available)
        if self.tavily_client:
            try:
                candidates = await self._search_tavily(query, max_sources)
                if candidates:
                    logger.info("tavily_search_success", count=len(candidates))
                    return {"method": "tavily", "candidates": candidates}
            except Exception as e:
                logger.warning("tavily_search_failed", error=str(e))
                state.add_warning(f"Tavily search failed: {e}")
        
        # Fallback to dataset registries
        try:
            candidates = await self._search_datasets(query, max_sources)
            logger.info("dataset_search_success", count=len(candidates))
            return {"method": "datasets", "candidates": candidates}
        except Exception as e:
            logger.error("all_search_methods_failed", error=str(e))
            return {"method": "failed", "candidates": []}
    
    async def observe(self, state: AgentState, action_result: Any) -> Dict[str, Any]:
        """Observe and probe discovered sources"""
        
        candidates = action_result["candidates"]
        
        # Probe each candidate
        probed_candidates = []
        
        for candidate in candidates:
            try:
                probed = await self._probe_source(candidate)
                probed_candidates.append(probed)
            except Exception as e:
                logger.warning(
                    "probe_failed",
                    url=candidate.url,
                    error=str(e),
                )
                probed_candidates.append(candidate)
        
        return {
            "method": action_result["method"],
            "candidates": probed_candidates,
            "count": len(probed_candidates),
        }
    
    async def reflect(
        self,
        state: AgentState,
        observation: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Evaluate search results and store to DB"""
        
        candidates = observation["candidates"]
        
        # Store sources to NeonDB
        if candidates:
            try:
                await save_sources(state.task_id, candidates)
                logger.info("sources_saved_to_db", count=len(candidates))
            except Exception as e:
                logger.error("sources_save_failed", error=str(e))
                state.add_error(f"Failed to save sources: {e}")
        
        # Update state
        state.candidate_sources = candidates
        
        if not candidates:
            return {"complete": True, "status": "no_sources_found"}
        
        return {
            "complete": True,
            "status": "success",
            "source_count": len(candidates),
        }
    
    @retry_with_backoff(max_retries=2)  # Reduced retries
    async def _search_tavily(
        self,
        query: str,
        max_results: int,
    ) -> List[CandidateSource]:
        """Search using Tavily API"""
        
        if not self.tavily_client:
            raise Exception("Tavily client not available")
        
        # Execute search
        response = self.tavily_client.search(
            query=query,
            max_results=max_results,
            search_depth="basic",  # Changed from "advanced" for faster results
        )
        
        # Parse results
        candidates = []
        for result in response.get("results", []):
            candidate = CandidateSource(
                name=result.get("title", "Unknown"),
                url=result["url"],
                source_type="html",
                trust_score=result.get("score", 0.5),
                metadata={
                    "snippet": result.get("content", ""),
                    "published_date": result.get("published_date"),
                },
            )
            candidates.append(candidate)
        
        return candidates
    
    async def _search_datasets(
        self,
        query: str,
        max_results: int,
    ) -> List[CandidateSource]:
        """
        Universal dataset/API discovery - NO hardcoded domains
        Uses external API registries and data catalogs
        """
        
        candidates = []
        
        # Try to find APIs/datasets from public registries
        # This is truly generic - works for any domain
        
        # 1. Try APIs.guru registry (comprehensive API directory)
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get("https://api.apis.guru/v2/list.json")
                if response.status_code == 200:
                    apis_registry = response.json()
                    # Search for relevant APIs based on query keywords
                    query_terms = set(query.lower().split())
                    
                    for api_name, api_info in list(apis_registry.items())[:50]:  # Limit search
                        api_desc = api_info.get("title", "").lower() + " " + api_info.get("description", "").lower()
                        # Check if any query term matches API description
                        if any(term in api_desc for term in query_terms if len(term) > 3):
                            versions = api_info.get("versions", {})
                            if versions:
                                latest_version = list(versions.values())[0]
                                api_url = latest_version.get("swaggerUrl", "")
                                if api_url:
                                    candidates.append(
                                        CandidateSource(
                                            name=api_info.get("title", api_name),
                                            url=api_url.replace("/swagger.json", ""),
                                            source_type="api",
                                            trust_score=0.8,
                                            metadata={
                                                "query": query,
                                                "description": api_info.get("description", ""),
                                                "api_registry": "apis.guru",
                                            },
                                        )
                                    )
                                    if len(candidates) >= max_results:
                                        break
                    
                    if candidates:
                        logger.info("apis_found_from_registry", count=len(candidates), registry="apis.guru")
        except Exception as e:
            logger.warning("api_registry_search_failed", registry="apis.guru", error=str(e))
        
        # 2. If not enough results, try data.gov catalog (works for any domain)
        if len(candidates) < max_results:
            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    response = await client.get(
                        f"https://catalog.data.gov/api/3/action/package_search?q={query.replace(' ', '+')}&rows={max_results}"
                    )
                    if response.status_code == 200:
                        data = response.json()
                        results = data.get("result", {}).get("results", [])
                        for result in results[:max_results - len(candidates)]:
                            resources = result.get("resources", [])
                            if resources:
                                resource = resources[0]  # Take first resource
                                candidates.append(
                                    CandidateSource(
                                        name=result.get("title", "Unknown Dataset"),
                                        url=resource.get("url", ""),
                                        source_type="dataset",
                                        trust_score=0.75,
                                        metadata={
                                            "query": query,
                                            "description": result.get("notes", ""),
                                            "format": resource.get("format", ""),
                                            "catalog": "data.gov",
                                        },
                                    )
                                )
                        
                        if results:
                            logger.info("datasets_found_from_catalog", count=len(results), catalog="data.gov")
            except Exception as e:
                logger.warning("dataset_catalog_search_failed", catalog="data.gov", error=str(e))
        
        return candidates[:max_results]
    
    async def _probe_source(self, candidate: CandidateSource) -> CandidateSource:
        """Probe source with HEAD request"""
        
        try:
            async with httpx.AsyncClient(timeout=5.0, follow_redirects=True) as client:
                response = await client.head(candidate.url)
                
                candidate.probe_status = response.status_code
                candidate.probe_headers = dict(response.headers)
                
                # Detect content type
                content_type = response.headers.get("content-type", "")
                if "json" in content_type or "graphql" in candidate.url:
                    candidate.source_type = "api"
                elif "html" in content_type:
                    candidate.source_type = "html"
                
                logger.debug(
                    "probe_success",
                    url=candidate.url,
                    status=candidate.probe_status,
                )
        
        except Exception as e:
            logger.debug("probe_failed", url=candidate.url, error=str(e))
            candidate.probe_status = 0
        
        return candidate