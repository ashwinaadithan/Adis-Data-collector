"""
VerifierAgent: Validates sources and computes trust scores
"""
import asyncio
from typing import Any, Dict, List
import httpx
from bs4 import BeautifulSoup
import json
from core.agent_base import BaseAgent
from graph.state import AgentState, CandidateSource, FilteredCandidateSource
from config.settings import get_settings
from utils.logger import get_logger
from utils.retry import retry_with_backoff

logger = get_logger(__name__)
settings = get_settings()


class VerifierAgent(BaseAgent):
    """
    Verifies source quality through probing
    - JSON-LD detection
    - Schema.org markup
    - Field availability check
    - Trust score computation
    """
    
    def __init__(self):
        super().__init__("VerifierAgent")
    
    async def reason(self, state: AgentState) -> Dict[str, Any]:
        """Plan verification strategy"""
        
        sources = state.candidate_sources
        required_fields = state.intent.required_fields
        
        return {
            "reasoning": f"Verify {len(sources)} sources for fields: {required_fields}",
            "sources_to_verify": len(sources),
            "required_fields": required_fields,
        }
    
    async def act(self, state: AgentState, thought: Dict[str, Any]) -> Any:
        """Execute verification"""
        
        sources = state.candidate_sources
        required_fields = thought["required_fields"]
        
        # Verify sources concurrently
        tasks = [
            self._verify_source(source, required_fields)
            for source in sources
        ]
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Filter out failures
        verified = []
        for result in results:
            if isinstance(result, Exception):
                logger.warning("verification_failed", error=str(result))
                continue
            if result:
                verified.append(result)
        
        return {"verified_sources": verified}
    
    async def observe(self, state: AgentState, action_result: Any) -> Dict[str, Any]:
        """Observe verification results"""
        
        verified = action_result["verified_sources"]
        
        # Categorize by type
        api_sources = [v for v in verified if v.source.source_type == "api"]
        json_ld_sources = [v for v in verified if v.source.has_json_ld]
        html_sources = [v for v in verified if v.source.source_type == "html"]
        
        return {
            "verified_sources": verified,
            "total": len(verified),
            "api_count": len(api_sources),
            "json_ld_count": len(json_ld_sources),
            "html_count": len(html_sources),
        }
    
    async def reflect(
        self,
        state: AgentState,
        observation: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Evaluate verification results and prioritize sources"""
        
        verified = observation["verified_sources"]
        
        if not verified:
            state.add_warning("No sources passed verification")
            return {"complete": True, "status": "no_verified_sources"}
        
        # PRIORITIZE SOURCES: Prefer e-commerce/data sites over forums/videos
        prioritized = self._prioritize_sources(verified)
        
        # Update state with prioritized sources
        state.filtered_sources = prioritized
        
        logger.info(
            "verification_complete",
            total=observation["total"],
            api=observation["api_count"],
            json_ld=observation["json_ld_count"],
            html=observation["html_count"],
        )
        
        return {
            "complete": True,
            "status": "success",
            "verified_count": len(prioritized),
        }
    
    def _prioritize_sources(
        self,
        sources: List[FilteredCandidateSource],
    ) -> List[FilteredCandidateSource]:
        """Prioritize sources: e-commerce > APIs > data sites > forums/videos"""
        
        # Define priority tiers based on domain patterns
        e_commerce_patterns = [
            "flipkart", "amazon", "ebay", "walmart", "bestbuy", "dell", "hp", 
            "lenovo", "asus", "acer", "shop", "store", "cart", "buy"
        ]
        
        forum_video_patterns = [
            "youtube", "reddit", "quora", "forum", "discuss", "stackoverflow",
            "twitter", "facebook", "instagram", "tiktok", "video", "social"
        ]
        
        def get_priority_score(source: FilteredCandidateSource) -> float:
            """Calculate priority score (higher = better)"""
            # Start with verification score and trust score
            score = source.verification_score + source.source.trust_score
            url_lower = source.source.url.lower()
            
            # Tier 1: E-commerce sites (priority boost)
            if any(pattern in url_lower for pattern in e_commerce_patterns):
                score += 0.3
                logger.debug("source_priority_boost", url=source.source.url, reason="e-commerce", boost=0.3)
            
            # Tier 2: Data/API sources (moderate boost)
            elif source.source.has_json_ld or source.source.has_schema_org:
                score += 0.15
                logger.debug("source_priority_boost", url=source.source.url, reason="structured_data", boost=0.15)
            
            # Tier 3: Forums/videos (penalty)
            elif any(pattern in url_lower for pattern in forum_video_patterns):
                score -= 0.2
                logger.debug("source_priority_penalty", url=source.source.url, reason="forum_or_video", penalty=0.2)
            
            return score
        
        # Sort by priority score (descending)
        prioritized = sorted(sources, key=get_priority_score, reverse=True)
        
        # Log prioritization
        if prioritized:
            top_sources = [s.source.url for s in prioritized[:3]]
            logger.info("sources_prioritized", top_3=top_sources)
        
        return prioritized
    
    @retry_with_backoff(max_retries=2)
    async def _verify_source(
        self,
        source: CandidateSource,
        required_fields: List[str],
    ) -> FilteredCandidateSource | None:
        """Verify single source"""
        
        # Skip if probe failed
        if source.probe_status and source.probe_status >= 400:
            logger.debug("skipping_failed_probe", url=source.url)
            return None
        
        try:
            # Fetch sample content
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(
                    source.url,
                    follow_redirects=True,
                    headers={"User-Agent": settings.playwright_user_agent},
                )
                
                if response.status_code >= 400:
                    return None
                
                content = response.text
                content_type = response.headers.get("content-type", "")
            
            # Parse based on content type
            if "json" in content_type:
                return await self._verify_json_source(source, content, required_fields)
            else:
                return await self._verify_html_source(source, content, required_fields)
        
        except Exception as e:
            logger.warning("verify_source_failed", url=source.url, error=str(e))
            return None
    
    async def _verify_json_source(
        self,
        source: CandidateSource,
        content: str,
        required_fields: List[str],
    ) -> FilteredCandidateSource | None:
        """Verify JSON API source"""
        
        try:
            data = json.loads(content)
            
            # Check if data is array or object
            sample = data
            if isinstance(data, list) and data:
                sample = data[0]
            elif isinstance(data, dict) and "data" in data:
                sample = data["data"]
                if isinstance(sample, list) and sample:
                    sample = sample[0]
            
            # Check field availability
            available_fields = self._extract_fields(sample)
            matching_fields = [f for f in required_fields if f in available_fields]
            
            verification_score = len(matching_fields) / len(required_fields) if required_fields else 1.0
            
            # More lenient: accept if we have any matching fields OR if no fields required
            if verification_score > 0.3 or (not required_fields and available_fields):
                return FilteredCandidateSource(
                    source=source,
                    expected_fields=matching_fields,
                    sample_data=sample,
                    verification_score=verification_score,
                    verification_notes=f"JSON API with {len(matching_fields)}/{len(required_fields) if required_fields else 'N/A'} fields",
                )
        
        except json.JSONDecodeError:
            logger.warning("invalid_json", url=source.url)
        
        return None
    
    async def _verify_html_source(
        self,
        source: CandidateSource,
        content: str,
        required_fields: List[str],
    ) -> FilteredCandidateSource | None:
        """Verify HTML source with JSON-LD/schema.org detection"""
        
        soup = BeautifulSoup(content, "lxml")
        
        # Check for JSON-LD
        json_ld = soup.find("script", {"type": "application/ld+json"})
        if json_ld:
            try:
                ld_data = json.loads(json_ld.string)
                source.has_json_ld = True
                
                available_fields = self._extract_fields(ld_data)
                matching_fields = [f for f in required_fields if f in available_fields]
                
                verification_score = len(matching_fields) / len(required_fields) if required_fields else 0.9
                
                # More lenient: accept if we have any matching fields OR if no fields required
                if verification_score > 0.3 or (not required_fields and available_fields):
                    return FilteredCandidateSource(
                        source=source,
                        expected_fields=matching_fields,
                        sample_data=ld_data,
                        verification_score=verification_score,
                        verification_notes=f"HTML with JSON-LD ({len(matching_fields)}/{len(required_fields) if required_fields else 'N/A'} fields)",
                    )
            except:
                pass
        
        # Check for Schema.org markup
        schema_items = soup.find_all(attrs={"itemtype": True})
        if schema_items:
            source.has_schema_org = True
            
            # Extract schema properties
            schema_data = {}
            for item in schema_items[:1]:  # Sample first item
                props = item.find_all(attrs={"itemprop": True})
                for prop in props:
                    prop_name = prop.get("itemprop")
                    schema_data[prop_name] = prop.get_text(strip=True)
            
            available_fields = list(schema_data.keys())
            matching_fields = [f for f in required_fields if f in available_fields]
            
            verification_score = len(matching_fields) / len(required_fields) if required_fields else 0.8
            
            # More lenient: accept if we have any matching fields
            if verification_score > 0.2 or (not required_fields and schema_data):
                return FilteredCandidateSource(
                    source=source,
                    expected_fields=matching_fields,
                    sample_data=schema_data,
                    verification_score=verification_score,
                    verification_notes=f"HTML with Schema.org ({len(matching_fields)}/{len(required_fields) if required_fields else 'N/A'} fields)",
                )
        
        # Fallback: heuristic HTML analysis - be more lenient
        # Check for common data patterns
        
        # Look for tables
        tables = soup.find_all("table")
        if tables:
            return FilteredCandidateSource(
                source=source,
                expected_fields=[],
                sample_data=None,
                verification_score=0.5,
                verification_notes="HTML with tables (may require Playwright)",
            )
        
        # Look for list-like structures (ul, ol, div containers)
        lists = soup.find_all(["ul", "ol"])
        if lists and len(lists) > 2:  # Multiple lists suggest structured content
            return FilteredCandidateSource(
                source=source,
                expected_fields=[],
                sample_data=None,
                verification_score=0.4,
                verification_notes="HTML with structured lists (may require LLM extraction)",
            )
        
        # Look for article/content containers
        article_tags = soup.find_all(["article", "main", "section"])
        if article_tags:
            # Check if article has substantial content (likely to have data)
            for article in article_tags[:1]:
                text_length = len(article.get_text(strip=True))
                if text_length > 500:  # Substantial content
                    return FilteredCandidateSource(
                        source=source,
                        expected_fields=[],
                        sample_data=None,
                        verification_score=0.3,
                        verification_notes="HTML article with substantial content (requires LLM extraction)",
                    )
        
        # Last resort: accept if page has meaningful content
        body_text = soup.find("body")
        if body_text:
            text_length = len(body_text.get_text(strip=True))
            if text_length > 1000:  # Substantial page content
                return FilteredCandidateSource(
                    source=source,
                    expected_fields=[],
                    sample_data=None,
                    verification_score=0.2,
                    verification_notes="HTML page with content (requires LLM/Playwright extraction)",
                )
        
        return None
    
    def _extract_fields(self, data: Any, prefix: str = "") -> List[str]:
        """Recursively extract field names from data structure"""
        
        fields = []
        
        if isinstance(data, dict):
            for key, value in data.items():
                field_name = f"{prefix}.{key}" if prefix else key
                fields.append(field_name)
                
                if isinstance(value, (dict, list)):
                    fields.extend(self._extract_fields(value, field_name))
        
        elif isinstance(data, list) and data:
            # Sample first item
            fields.extend(self._extract_fields(data[0], prefix))
        
        return fields