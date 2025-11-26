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
from utils.retry import retry_with_backoff
from db.neon_client import save_sources
from core.model_mesh import get_model_mesh
import json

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
        """Execute search with 3-step process: Understand -> Search -> Reason"""
        
        raw_query = thought["query"]
        max_sources = thought["max_sources"]
        
        # Step 1: Understand Query (LLM)
        try:
            understanding = await self._understand_query(raw_query)
            search_query = understanding.get("search_query", raw_query)
            state.intent.entities = understanding.get("entities", [])
            logger.info("query_understood", original=raw_query, search=search_query, entities=state.intent.entities)
        except Exception as e:
            logger.warning("query_understanding_failed", error=str(e))
            search_query = raw_query

        # Step 2: Search (Tavily)
        candidates = []
        if self.tavily_client:
            try:
                candidates = await self._search_tavily(search_query, max_sources * 2) # Get more candidates for filtering
                if candidates:
                    logger.info("tavily_search_success", count=len(candidates))
            except Exception as e:
                logger.warning("tavily_search_failed", error=str(e))
                state.add_warning(f"Tavily search failed: {e}")
        
        # Fallback to datasets if Tavily fails or returns few results
        if len(candidates) < 5:
            try:
                dataset_candidates = await self._search_datasets(search_query, max_sources)
                candidates.extend(dataset_candidates)
            except Exception as e:
                logger.error("dataset_search_failed", error=str(e))

        if not candidates:
            return {"method": "failed", "candidates": []}

        # Step 3: Reason over results (LLM)
        try:
            reasoning_result = await self._reason_over_results(candidates, state.intent)
            filtered_candidates = reasoning_result.get("selected_candidates", candidates)
            state.search_reasoning = reasoning_result.get("reasoning", "No reasoning provided")
            
            # Map back to CandidateSource objects (LLM returns dicts)
            final_candidates = []
            url_map = {c.url: c for c in candidates}
            
            for fc in filtered_candidates:
                url = fc.get("url")
                if url in url_map:
                    candidate = url_map[url]
                    # Update metadata with LLM insights
                    candidate.metadata["relevance_reason"] = fc.get("reason", "")
                    final_candidates.append(candidate)
            
            # If LLM filtering failed to map back, use original top N
            if not final_candidates:
                final_candidates = candidates[:max_sources]
                
            logger.info("reasoning_complete", original_count=len(candidates), final_count=len(final_candidates))
            # Log individual sources for real-time UI updates
            for candidate in final_candidates:
                logger.info(
                    "source_found",
                    title=candidate.name,
                    url=candidate.url,
                    snippet=candidate.metadata.get("snippet", "")[:200]
                )
                
            return {"method": "llm_reasoning", "selected_candidates": final_candidates[:max_sources]}
            
        except Exception as e:
            logger.warning("reasoning_failed", error=str(e))
            return {"method": "tavily_raw", "candidates": candidates[:max_sources]}

    async def _understand_query(self, query: str) -> Dict[str, Any]:
        """Step 1: Transform user query into clean search request"""
        model_mesh = get_model_mesh()
        
        prompt = f"""
        You are a search query optimizer.
        USER QUERY: "{query}"
        
        TASK:
        1. Extract core intent (what is the user looking for?)
        2. Identify entities (product names, brands, specs)
        3. Create a clean, keyword-focused search query for a search engine.
        4. Identify constraints (price, location, condition)
        
        OUTPUT JSON ONLY:
        {{
            "intent": "string",
            "entities": ["string"],
            "search_query": "string",
            "constraints": ["string"]
        }}
        """
        
        result = await model_mesh.route(
            task_type="generate",
            payload={
                "prompt": prompt,
                "temperature": 0.2,
                "max_tokens": 500,
            }
        )
        response = result["result"]
        
        try:
            # Extract JSON from response
            text = response.strip()
            if "```json" in text:
                text = text.split("```json")[1].split("```")[0]
            elif "```" in text:
                text = text.split("```")[1].split("```")[0]
            return json.loads(text)
        except Exception as e:
            logger.warning("query_understanding_json_parse_failed", error=str(e))
            return {"search_query": query}

    async def _reason_over_results(self, candidates: List[CandidateSource], intent: Any) -> Dict[str, Any]:
        """Step 3: Filter and score search results"""
        model_mesh = get_model_mesh()
        
        # Prepare candidates for LLM
        candidates_summary = []
        for i, c in enumerate(candidates[:15]): # Limit to top 15 for context window
            candidates_summary.append({
                "id": i,
                "title": c.name,
                "url": c.url,
                "snippet": c.metadata.get("snippet", "")[:200]
            })
            
        prompt = f"""
        You are a search result analyst.
        USER INTENT: {intent.query}
        SEARCH RESULTS:
        {json.dumps(candidates_summary, indent=2)}
        
        TASK:
        1. Analyze which results are most relevant to the user's intent.
        2. Filter out irrelevant results (e.g. accessories when searching for main product).
        3. Select top results that likely contain the required data.
        
        OUTPUT JSON ONLY:
        {{
            "reasoning": "Brief explanation of selection strategy",
            "selected_candidates": [
                {{ "url": "url1", "reason": "why relevant" }},
                ...
            ]
        }}
        """
        
        result = await model_mesh.route(
            task_type="generate",
            payload={
                "prompt": prompt,
                "temperature": 0.2,
                "max_tokens": 1000,
            }
        )
        response = result["result"]
        
        try:
            text = response.strip()
            if "```json" in text:
                text = text.split("```json")[1].split("```")[0]
            elif "```" in text:
                text = text.split("```")[1].split("```")[0]
            return json.loads(text)
        except Exception as e:
            logger.warning("reasoning_json_parse_failed", error=str(e))
            return {"selected_candidates": []}
    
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