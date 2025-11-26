"""
CollectorAgent: Extracts structured data from verified sources
API-first → Static HTML → Playwright fallback
"""
import asyncio
from typing import Any, Dict, List, Optional
import httpx
from bs4 import BeautifulSoup
import json
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeout
from core.agent_base import BaseAgent
from graph.state import AgentState, FilteredCandidateSource, ExtractedRecord
from config.settings import get_settings
from utils.logger import get_logger
from utils.retry import retry_with_backoff
from core.model_mesh import get_model_mesh

logger = get_logger(__name__)
settings = get_settings()


class CollectorAgent(BaseAgent):
    """
    ADVANCED Universal Data Collector
    
    Features:
    - Intelligent site type detection (e-commerce, content, social, etc.)
    - Multi-strategy extraction with smart fallbacks
    - Pattern-based field recognition
    - Anti-bot bypass techniques
    - Dynamic content handling
    - Adaptive pagination
    - Data normalization & cleaning
    
    Extraction Priority:
    1. API endpoints (JSON) - Fastest, most reliable
    2. JSON-LD structured data - Standard, high quality
    3. Schema.org microdata - Semantic markup
    4. Pattern-based HTML extraction - Universal patterns
    5. ML-enhanced scraping - Context-aware
    6. LLM extraction - Intelligent fallback
    7. Playwright (JavaScript) - Last resort, resource-intensive
    """
    
    def __init__(self):
        super().__init__("CollectorAgent")
        self.playwright_semaphore = asyncio.Semaphore(settings.playwright_concurrency)
        
        # Site type patterns for intelligent extraction
        self.site_patterns = {
            'ecommerce': ['amazon', 'ebay', 'flipkart', 'myntra', 'shopify', 'woocommerce'],
            'content': ['medium', 'substack', 'wordpress', 'blog'],
            'social': ['reddit', 'twitter', 'facebook', 'linkedin'],
            'video': ['youtube', 'vimeo', 'dailymotion'],
            'movies': ['imdb', 'rottentomatoes', 'letterboxd', 'tmdb'],
            'books': ['goodreads', 'amazon.com/books', 'bookdepository'],
            'jobs': ['linkedin.com/jobs', 'indeed', 'glassdoor', 'naukri'],
        }
    
    async def reason(self, state: AgentState) -> Dict[str, Any]:
        """Plan extraction strategy"""
        
        sources = state.filtered_sources
        
        # Categorize sources
        api_sources = [s for s in sources if s.source.source_type in ["api", "json"]]
        html_sources = [s for s in sources if s.source.source_type == "html"]
        
        return {
            "reasoning": f"Extract from {len(sources)} sources: {len(api_sources)} API, {len(html_sources)} HTML",
            "api_count": len(api_sources),
            "html_count": len(html_sources),
        }
    
    async def act(self, state: AgentState, thought: Dict[str, Any]) -> Any:
        """Execute data collection"""
        
        sources = state.filtered_sources
        required_fields = state.intent.required_fields
        max_records = state.intent.max_records
        
        # Collect from sources concurrently
        tasks = [
            self._collect_from_source(source, required_fields, max_records, state)
            for source in sources
        ]
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Flatten and filter records
        all_records = []
        successful_sources = 0
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.warning(
                    "collection_failed",
                    source_url=sources[i].source.url if i < len(sources) else "unknown",
                    error=str(result)
                )
                continue
            if result:
                all_records.extend(result)
                successful_sources += 1
        
        # Apply query filters (e.g., "rating above 8")
        filtered_records = self._apply_query_filters(all_records, state.intent.query, required_fields)
        
        # Log collection results
        if filtered_records:
            logger.info(
                "collection_from_sources",
                total_records=len(filtered_records),
                filtered_from=len(all_records),
                sources_processed=successful_sources,
                sources_total=len(sources),
            )
        
        # Limit total records (but collect from all sources first)
        filtered_records = filtered_records[:max_records]
        
        # Final Validation: Check relevance with LLM
        validated_records = await self._validate_records_with_llm(filtered_records, state.intent.query)
        
        if len(validated_records) < len(filtered_records):
            logger.info(
                "validation_filtered_records", 
                original=len(filtered_records), 
                validated=len(validated_records)
            )
        
        return {"records": validated_records}
    
    def _apply_query_filters(
        self,
        records: List[ExtractedRecord],
        query: str,
        required_fields: List[str],
    ) -> List[ExtractedRecord]:
        """Apply filters based on user query (e.g., 'rating above 8')"""
        import re
        
        filtered = []
        query_lower = query.lower()
        
        # Extract price filter from query (e.g., "under 50k", "below 2 lakh")
        price_filter = None
        price_operator = None  # 'under' or 'above'
        price_patterns = [
            (r'(?:under|below|less\s+than)\s+(\d+)\s*k', 1000, 'under'),  # "under 50k"
            (r'(?:under|below|less\s+than)\s+(\d+)\s*(?:lakh|lac)', 100000, 'under'),  # "under 2 lakh"
            (r'(?:above|over|more\s+than)\s+(\d+)\s*k', 1000, 'above'),  # "above 50k"
            (r'(?:above|over|more\s+than)\s+(\d+)\s*(?:lakh|lac)', 100000, 'above'),  # "above 2 lakh"
            (r'(?:under|below|less\s+than)\s*₹?\s*(\d+)', 1, 'under'),  # "under 50000"
            (r'(?:above|over|more\s+than)\s*₹?\s*(\d+)', 1, 'above'),  # "above 50000"
        ]
        
        for pattern, multiplier, operator in price_patterns:
            match = re.search(pattern, query_lower)
            if match:
                try:
                    price_filter = float(match.group(1)) * multiplier
                    price_operator = operator
                    logger.info("query_filter_detected", type="price", threshold=price_filter, operator=operator)
                    break
                except:
                    pass
        
        # Extract rating filter from query
        rating_filter = None
        rating_patterns = [
            r'rating\s+(?:above|over|greater than)\s+(\d+\.?\d*)',
            r'rating\s*>\s*(\d+\.?\d*)',
            r'above\s+(\d+\.?\d*)',
        ]
        for pattern in rating_patterns:
            match = re.search(pattern, query_lower)
            if match:
                try:
                    rating_filter = float(match.group(1))
                    logger.info("query_filter_detected", type="rating", threshold=rating_filter)
                    break
                except:
                    pass
        
        for record in records:
            # Apply price filter if detected
            if price_filter and "price" in record.fields:
                try:
                    record_price = float(record.fields["price"])
                    if price_operator == "under" and record_price > price_filter:
                        logger.debug(
                            "record_filtered_by_price",
                            name=record.fields.get("name", "unknown")[:30],
                            price=record_price,
                            threshold=price_filter,
                            operator=price_operator
                        )
                        continue  # Skip this record
                    elif price_operator == "above" and record_price < price_filter:
                        logger.debug(
                            "record_filtered_by_price",
                            name=record.fields.get("name", "unknown")[:30],
                            price=record_price,
                            threshold=price_filter,
                            operator=price_operator
                        )
                        continue  # Skip this record
                except:
                    pass  # If price is invalid, keep the record
            
            # Apply rating filter if detected
            if rating_filter and "rating" in record.fields:
                try:
                    record_rating = float(record.fields["rating"])
                    if record_rating < rating_filter:
                        logger.debug(
                            "record_filtered_by_rating",
                            name=record.fields.get("name", "unknown")[:30],
                            rating=record_rating,
                            threshold=rating_filter,
                        )
                        continue  # Skip this record
                except:
                    pass  # If rating is invalid, keep the record
            
            filtered.append(record)
        
        return filtered
    
    async def _validate_records_with_llm(
        self,
        records: List[ExtractedRecord],
        query: str,
    ) -> List[ExtractedRecord]:
        """Validate that extracted records actually match the user query"""
        if not records:
            return []
            
        # Group records for batch validation (save tokens)
        batch_size = 10
        validated_records = []
        
        for i in range(0, len(records), batch_size):
            batch = records[i:i+batch_size]
            
            # Prepare batch for LLM
            items_to_check = []
            for j, record in enumerate(batch):
                items_to_check.append({
                    "id": j,
                    "name": record.fields.get("name", "Unknown"),
                    "description": record.fields.get("description", "")[:100],
                    "price": record.fields.get("price"),
                })
            
            prompt = f"""
            You are a data validator.
            USER QUERY: "{query}"
            
            ITEMS TO CHECK:
            {json.dumps(items_to_check, indent=2)}
            
            TASK:
            1. Check if each item is RELEVANT to the user query.
            2. Mark "valid": false for accessories, parts, or unrelated items (e.g. laptop bag when searching for laptop).
            3. Mark "valid": false for items that clearly don't match constraints (e.g. wrong brand).
            
            OUTPUT JSON ONLY:
            [
                {{ "id": 0, "valid": true }},
                {{ "id": 1, "valid": false, "reason": "is an accessory" }}
            ]
            """
            
            try:
                model_mesh = get_model_mesh()
                result = await model_mesh.route(
                    task_type="generate",
                    payload={
                        "prompt": prompt,
                        "max_tokens": 1000,
                        "temperature": 0.1,
                        "json_mode": True
                    },
                )
                
                response_text = result["result"]
                if "```json" in response_text:
                    response_text = response_text.split("```json")[1].split("```")[0]
                elif "```" in response_text:
                    response_text = response_text.split("```")[1].split("```")[0]
                    
                validation_results = json.loads(response_text)
                
                # Map back to records
                valid_indices = {item["id"] for item in validation_results if item.get("valid", True)}
                
                for j, record in enumerate(batch):
                    if j in valid_indices:
                        validated_records.append(record)
                    else:
                        logger.debug("record_rejected_by_llm", name=record.fields.get("name"), query=query)
                        
            except Exception as e:
                logger.warning("validation_failed_batch", error=str(e))
                # On failure, be permissive and keep records
                validated_records.extend(batch)
                
        return validated_records
    
    async def observe(self, state: AgentState, action_result: Any) -> Dict[str, Any]:
        """Observe collection results"""
        
        records = action_result["records"]
        
        # Categorize by extraction method
        by_method = {}
        for record in records:
            method = record.extraction_method
            by_method[method] = by_method.get(method, 0) + 1
        
        return {
            "records": records,
            "total": len(records),
            "by_method": by_method,
        }
    
    async def reflect(
        self,
        state: AgentState,
        observation: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Evaluate collection results"""
        
        records = observation["records"]
        
        # Track collector runs to avoid infinite loops
        if "CollectorAgent" not in state.agent_trace:
            state.agent_trace["CollectorAgent"] = {}
        state.agent_trace["CollectorAgent"]["runs"] = state.agent_trace["CollectorAgent"].get("runs", 0) + 1
        
        # Merge new records with existing ones (avoid duplicates by data_hash)
        existing_hashes = {r.data_hash for r in state.extracted_records}
        new_records = [r for r in records if r.data_hash not in existing_hashes]
        
        # Update state - append new records, not replace
        state.extracted_records.extend(new_records)
        
        if not records and not state.extracted_records:
            state.add_error("No records extracted")
            reflection = {"complete": True, "status": "no_records"}
            # Store reflection status for workflow routing
            state.agent_trace["CollectorAgent"]["last_reflection"] = reflection
            return reflection
        
        logger.info(
            "collection_complete",
            total=observation["total"],
            new_records=len(new_records),
            total_extracted=len(state.extracted_records),
            by_method=observation["by_method"],
        )
        
        # Check if we've collected enough records OR if we're not finding new records
        max_records = state.intent.max_records
        
        # If no new records found, we've exhausted sources - mark complete
        if len(new_records) == 0 and len(state.extracted_records) > 0:
            reflection = {
                "complete": True,
                "status": "exhausted",
                "record_count": len(state.extracted_records),
                "message": "No new records found - sources exhausted",
            }
            # Store reflection status for workflow routing
            state.agent_trace["CollectorAgent"]["last_reflection"] = reflection
            return reflection
        
        if len(state.extracted_records) >= max_records:
            reflection = {
                "complete": True,
                "status": "success",
                "record_count": len(state.extracted_records),
            }
            # Store reflection status for workflow routing
            state.agent_trace["CollectorAgent"]["last_reflection"] = reflection
            return reflection
        
        # Continue collecting if we found new records and haven't reached max
        if len(new_records) > 0:
            reflection = {
                "complete": False,
                "status": "continuing",
                "record_count": len(state.extracted_records),
                "needs_more": len(state.extracted_records) < max_records,
            }
            # Store reflection status for workflow routing
            state.agent_trace["CollectorAgent"]["last_reflection"] = reflection
            return reflection
        
        # No new records but not at max - mark complete (exhausted sources)
        reflection = {
            "complete": True,
            "status": "exhausted",
            "record_count": len(state.extracted_records),
        }
        # Store reflection status for workflow routing
        state.agent_trace["CollectorAgent"]["last_reflection"] = reflection
        return reflection
    
    def _detect_site_type(self, url: str) -> str:
        """Detect site type for optimized extraction strategy"""
        url_lower = url.lower()
        
        for site_type, patterns in self.site_patterns.items():
            if any(pattern in url_lower for pattern in patterns):
                logger.info("site_type_detected", url=url, type=site_type)
                return site_type
        
        return 'generic'
    
    async def _collect_from_source(
        self,
        source: FilteredCandidateSource,
        required_fields: List[str],
        max_records: int,
        state: AgentState,
    ) -> List[ExtractedRecord]:
        """
        ENHANCED: Collect from single source with intelligent strategy selection
        
        Strategy:
        1. Detect site type (e-commerce, content, social, etc.)
        2. Try optimal extraction method first
        3. Fallback through progressively more aggressive methods
        4. Apply site-specific optimizations
        """
        
        source_type = source.source.source_type
        site_type = self._detect_site_type(source.source.url)
        
        try:
            # Priority 1: API endpoints (fastest, most reliable)
            if source_type in ["api", "json"]:
                return await self._collect_from_api(source, required_fields, max_records)
            
            # Priority 2: Structured data (JSON-LD, Schema.org)
            if source.source.has_json_ld:
                records = await self._collect_from_json_ld(source, required_fields)
                if records:
                    return records
            
            if source.source.has_schema_org:
                records = await self._collect_from_schema(source, required_fields)
                if records:
                    return records
            
            # Priority 3: Advanced HTML extraction with site-specific strategies
            records = await self._collect_from_html_enhanced(
                source, required_fields, max_records, site_type
            )
            if records:
                return records
            
            # Priority 4: Original HTML scraper (backward compatibility)
            records = await self._collect_from_html(source, required_fields, max_records)
            if records:
                return records
            
            # Priority 5: LLM-based extraction (intelligent fallback)
            records = await self._collect_with_llm(
                source, required_fields, max_records, state.intent.query
            )
            if records:
                return records
            
            # Priority 6: Playwright (last resort - JavaScript rendering)
            records = await self._collect_with_playwright(source, required_fields, max_records)
            return records
        
        except Exception as e:
            logger.error(
                "collection_error",
                url=source.source.url,
                error=str(e),
            )
            return []
    
    @retry_with_backoff(max_retries=2)
    async def _collect_from_api(
        self,
        source: FilteredCandidateSource,
        required_fields: List[str],
        max_records: int,
    ) -> List[ExtractedRecord]:
        """Extract from JSON API"""
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(source.source.url)
            response.raise_for_status()
            data = response.json()
        
        # Handle different API response structures
        items = []
        if isinstance(data, list):
            items = data
        elif isinstance(data, dict):
            # Try common keys
            for key in ["data", "results", "items", "records"]:
                if key in data:
                    items = data[key]
                    if isinstance(items, list):
                        break
        
        if not isinstance(items, list):
            items = [data]
        
        # Extract records
        records = []
        for item in items[:max_records]:
            extracted_fields = self._extract_fields_from_dict(item, required_fields)
            if extracted_fields:
                records.append(
                    ExtractedRecord(
                        fields=extracted_fields,
                        source_url=source.source.url,
                        source_name=source.source.name,
                        extraction_method="api",
                    )
                )
        
        return records
    
    async def _collect_from_json_ld(
        self,
        source: FilteredCandidateSource,
        required_fields: List[str],
    ) -> List[ExtractedRecord]:
        """Extract from JSON-LD in HTML"""
        
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(source.source.url)
            content = response.text
        
        soup = BeautifulSoup(content, "lxml")
        json_ld_scripts = soup.find_all("script", {"type": "application/ld+json"})
        
        records = []
        for script in json_ld_scripts:
            try:
                data = json.loads(script.string)
                
                # Handle @graph arrays (common in schema.org JSON-LD)
                items_to_process = []
                if isinstance(data, dict):
                    if "@graph" in data:
                        items_to_process = data["@graph"]
                    elif "itemListElement" in data:
                        # Handle ItemList (product listings)
                        items_to_process = data["itemListElement"]
                    else:
                        items_to_process = [data]
                elif isinstance(data, list):
                    items_to_process = data
                else:
                    continue
                
                # Extract from each item
                for item in items_to_process:
                    if isinstance(item, dict):
                        # For ItemList elements, extract the nested item
                        if "item" in item and isinstance(item["item"], dict):
                            item = item["item"]
                        
                        extracted_fields = self._extract_fields_from_dict(item, required_fields)
                        if extracted_fields:
                            records.append(
                                ExtractedRecord(
                                    fields=extracted_fields,
                                    source_url=source.source.url,
                                    source_name=source.source.name,
                                    extraction_method="json_ld",
                                )
                            )
            except Exception as e:
                logger.debug("json_ld_parse_error", error=str(e))
                continue
        
        return records
    
    async def _collect_from_schema(
        self,
        source: FilteredCandidateSource,
        required_fields: List[str],
    ) -> List[ExtractedRecord]:
        """Extract from Schema.org markup"""
        
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(source.source.url)
            content = response.text
        
        soup = BeautifulSoup(content, "lxml")
        schema_items = soup.find_all(attrs={"itemtype": True})
        
        records = []
        for item in schema_items:
            schema_data = {}
            
            # Extract all properties within this item
            props = item.find_all(attrs={"itemprop": True})
            for prop in props:
                prop_name = prop.get("itemprop")
                
                # Check if prop has itemscope (nested object like Offer)
                if prop.get("itemscope") is not None:
                    # Nested object - extract its properties
                    nested_data = {}
                    nested_props = prop.find_all(attrs={"itemprop": True})
                    for nested_prop in nested_props:
                        nested_name = nested_prop.get("itemprop")
                        nested_data[nested_name] = nested_prop.get_text(strip=True) or nested_prop.get("content")
                    
                    # Store nested object
                    schema_data[prop_name] = nested_data
                else:
                    # Simple property - get text or content attribute
                    value = prop.get_text(strip=True) or prop.get("content")
                    schema_data[prop_name] = value
            
            extracted_fields = self._extract_fields_from_dict(schema_data, required_fields)
            if extracted_fields:
                records.append(
                    ExtractedRecord(
                        fields=extracted_fields,
                        source_url=source.source.url,
                        source_name=source.source.name,
                        extraction_method="schema_org",
                    )
                )
        
        return records
    
    async def _collect_from_html(
        self,
        source: FilteredCandidateSource,
        required_fields: List[str],
        max_records: int,
    ) -> List[ExtractedRecord]:
        """Extract from HTML using advanced scraper with pagination support"""
        
        from utils.scraper import get_scraper
        
        scraper = get_scraper()
        records = []
        
        try:
            # Use advanced scraper with pagination support
            scraped_data = await scraper.scrape_with_pagination(
                url=source.source.url,
                max_pages=3,  # Scrape up to 3 pages
            )
            
            # Convert scraped data to ExtractedRecords
            for data_item in scraped_data[:max_records]:
                extracted = self._extract_fields_from_dict(data_item, required_fields)
                if extracted:
                    records.append(
                        ExtractedRecord(
                            fields=extracted,
                            source_url=source.source.url,
                            source_name=source.source.name,
                            extraction_method="advanced_scraper",
                        )
                    )
            
            logger.info(
                "advanced_scrape_complete",
                url=source.source.url,
                records_found=len(records),
            )
            
        except Exception as e:
            logger.warning("advanced_scrape_failed", url=source.source.url, error=str(e))
        
        return records
    
    async def _collect_from_html_enhanced(
        self,
        source: FilteredCandidateSource,
        required_fields: List[str],
        max_records: int,
        site_type: str,
    ) -> List[ExtractedRecord]:
        """
        ADVANCED: Enhanced HTML extraction with intelligent pattern recognition
        
        Features:
        - Site-specific extraction strategies
        - Universal CSS selector patterns
        - Semantic HTML understanding
        - Data normalization & cleaning
        - Anti-bot header rotation
        """
        
        try:
            # Fetch with anti-bot headers
            headers = {
                'User-Agent': settings.playwright_user_agent,
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                'Accept-Language': 'en-US,en;q=0.5',
                'Accept-Encoding': 'gzip, deflate, br',
                'DNT': '1',
                'Connection': 'keep-alive',
                'Upgrade-Insecure-Requests': '1',
            }
            
            async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
                response = await client.get(source.source.url, headers=headers)
                response.raise_for_status()
                html_content = response.text
            
            soup = BeautifulSoup(html_content, 'lxml')
            records = []
            
            # Remove noise
            for tag in soup.find_all(['script', 'style', 'noscript', 'svg', 'path']):
                tag.decompose()
            
            # Strategy 1: Universal product/item cards (works for e-commerce, content, etc.)
            card_selectors = [
                # E-commerce products
                '[data-component-type="s-search-result"]',  # Amazon
                '.product-item', '.product-card', '.product',
                '[itemtype*="Product"]',
                # Content articles
                'article', '.article', '.post', '.story',
                # Generic cards
                '.card', '[class*="card"]', '[class*="item"]',
                # List items that look like cards
                'li[class*="product"]', 'li[class*="item"]',
                'div[class*="listing"]', 'div[class*="result"]',
            ]
            
            items = []
            for selector in card_selectors:
                found = soup.select(selector)
                if found and len(found) >= 2:  # Need at least 2 for pattern
                    items = found
                    logger.info("pattern_matched", selector=selector, count=len(items))
                    break
            
            # Strategy 2: Table rows (for tabular data)
            if not items:
                tables = soup.find_all('table')
                for table in tables:
                    rows = table.find_all('tr')
                    if len(rows) >= 3:  # Header + at least 2 data rows
                        logger.info("table_pattern_matched", rows=len(rows)-1)
                        
                        # Use specialized table extraction
                        table_records = self._extract_from_table(table, required_fields)
                        for record in table_records[:max_records]:
                            record.source_url = source.source.url
                            record.source_name = source.source.name
                            records.append(record)
                        
                        # If we got records from table, return early
                        if records:
                            logger.info(
                                "html_enhanced_success",
                                url=source.source.url,
                                records=len(records),
                                site_type=site_type,
                                method="table_extraction"
                            )
                            return records
                        break
            
            # Strategy 3: Repeated structural patterns (ML-like pattern detection)
            if not items:
                items = self._find_repeated_structures(soup)
            
            # Extract data from found items
            extracted_count = 0
            filtered_count = 0
            
            for i, item in enumerate(items[:max_records * 2]):  # Get extra, will filter
                try:
                    extracted = self._extract_from_element_enhanced(
                        item, required_fields, site_type
                    )
                    
                    if extracted:
                        extracted_count += 1
                        
                        # Debug: Log what was extracted
                        if i < 3:  # Only log first 3 to avoid spam
                            logger.debug(
                                "extraction_sample",
                                index=i,
                                fields_found=list(extracted.keys()),
                                name=extracted.get('name', '')[:50],
                            )
                        
                        if self._is_valid_extraction(extracted, required_fields):
                            records.append(
                                ExtractedRecord(
                                    fields=extracted,
                                    source_url=source.source.url,
                                    source_name=source.source.name,
                                    extraction_method="html_enhanced",
                                )
                            )
                            
                            if len(records) >= max_records:
                                break
                        else:
                            filtered_count += 1
                            if i < 3:  # Log why first few were filtered
                                logger.debug(
                                    "extraction_filtered",
                                    index=i,
                                    reason="validation_failed",
                                    extracted=extracted,
                                )
                
                except Exception as e:
                    logger.debug("item_extraction_failed", index=i, error=str(e))
                    continue
            
            # Summary logging
            if extracted_count > 0 and len(records) == 0:
                logger.warning(
                    "all_extractions_filtered",
                    url=source.source.url,
                    extracted=extracted_count,
                    filtered=filtered_count,
                    reason="All items failed validation - check field requirements",
                )
            
            if records:
                logger.info(
                    "html_enhanced_success",
                    url=source.source.url,
                    records=len(records),
                    site_type=site_type,
                )
            
            return records
        
        except Exception as e:
            logger.warning(
                "html_enhanced_failed",
                url=source.source.url,
                error=str(e),
            )
            return []
    
    def _find_repeated_structures(self, soup: BeautifulSoup, min_repetitions: int = 3) -> List:
        """
        ML-inspired: Find repeated HTML structures (likely data items)
        
        This finds divs/sections that appear multiple times with similar structure,
        which usually indicates a list of products/articles/items.
        """
        from collections import Counter
        
        # Get all divs with classes
        potential_items = soup.find_all(['div', 'article', 'section', 'li'])
        
        # Group by class signature
        class_patterns = Counter()
        items_by_pattern = {}
        
        for elem in potential_items:
            classes = elem.get('class', [])
            if not classes:
                continue
            
            # Create a signature from classes
            signature = ' '.join(sorted(classes))
            
            # Only consider if element has substantial content
            text = elem.get_text(strip=True)
            if len(text) > 20 and len(text) < 5000:  # Not too small, not too large
                class_patterns[signature] += 1
                
                if signature not in items_by_pattern:
                    items_by_pattern[signature] = []
                items_by_pattern[signature].append(elem)
        
        # Find most common pattern with enough repetitions
        for signature, count in class_patterns.most_common(10):
            if count >= min_repetitions:
                logger.info(
                    "repeated_structure_found",
                    pattern=signature[:50],
                    count=count,
                )
                return items_by_pattern[signature]
        
        return []
    
    async def _extract_with_llm(
        self,
        html_content: str,
        required_fields: List[str],
        site_type: str,
    ) -> List[Dict[str, Any]]:
        """
        Extract data using LLM (Smart Parser)
        
        Uses a lightweight model to parse simplified HTML into structured JSON.
        """
        try:
            # 1. Simplify HTML (remove scripts, styles, comments)
            soup = BeautifulSoup(html_content, 'html.parser')
            for tag in soup(['script', 'style', 'svg', 'noscript', 'iframe', 'header', 'footer', 'nav']):
                tag.decompose()
            
            # Get text content with some structure preserved
            # We use a custom separator to keep block elements distinct
            clean_html = soup.get_text(separator='\n', strip=True)[:15000]  # Limit context window
            
            # 2. Construct Prompt
            fields_str = ", ".join(required_fields)
            prompt = f"""
            You are a precise data extraction agent.
            
            TASK: Extract the following fields: [{fields_str}]
            SOURCE: The text content below is from a {site_type} website.
            
            INSTRUCTIONS:
            1. Return ONLY a valid JSON list of objects.
            2. Each object must have keys: {fields_str}.
            3. If a field is missing, use null.
            4. Do not include "Add to cart", "Menu", or other UI text in descriptions.
            5. Extract numerical values as numbers where possible (e.g. price).
            
            CONTENT:
            {clean_html}
            
            JSON OUTPUT:
            """
            
            # 3. Call LLM
            model_mesh = get_model_mesh()
            result = await model_mesh.route(
                task_type="generate",
                payload={
                    "prompt": prompt,
                    "max_tokens": 2000,
                    "temperature": 0.1,  # Low temperature for precision
                    "json_mode": True,   # Enforce JSON if supported
                },
            )
            
            response_text = result["result"]
            
            # 4. Parse JSON
            # Handle potential markdown code blocks
            if "```json" in response_text:
                response_text = response_text.split("```json")[1].split("```")[0]
            elif "```" in response_text:
                response_text = response_text.split("```")[1].split("```")[0]
                
            data = json.loads(response_text.strip())
            
            if isinstance(data, dict):
                data = [data]
                
            logger.info("llm_extraction_success", count=len(data))
            return data
            
        except Exception as e:
            logger.error("llm_extraction_failed", error=str(e))
            return []


    def _extract_from_element_enhanced(
        self,
        element,
        required_fields: List[str],
        site_type: str,
    ) -> Dict[str, Any]:
        """
        ADVANCED: Extract fields from HTML element with intelligent selectors
        
        Uses site-specific patterns and universal fallbacks.
        """
        import re
        extracted = {}
        
        # ========== URL (Specific Item Link) ==========
        # Try to find the specific link to this item
        item_link = None
        
        # Check if element itself is a link
        if element.name == 'a' and element.get('href'):
            item_link = element.get('href')
        else:
            # Look for link inside
            # Prioritize links in title/name
            link_selectors = [
                'a.product-link', 'a.title', 'h2 a', 'h3 a', '.name a',
                'a[itemprop="url"]', 'a'
            ]
            for selector in link_selectors:
                link_elem = element.select_one(selector)
                if link_elem and link_elem.get('href'):
                    item_link = link_elem.get('href')
                    break
        
        if item_link:
            # Normalize URL (handle relative paths)
            # Note: We don't have base URL here easily, but we can try to guess or leave it relative
            # The caller might need to resolve it against source.source.url
            extracted['url'] = item_link
            extracted['link'] = item_link
        
        # ========== NAME/TITLE ==========
        if 'name' in required_fields or not required_fields:
            name = None
            
            # Try semantic tags first
            name_selectors = [
                'h1', 'h2', 'h3',
                '[itemprop="name"]',
                '.product-title', '.title', '.name',
                '[class*="title"]', '[class*="name"]',
                'a.product-link', 'a[class*="title"]',
            ]
            
            for selector in name_selectors:
                elem = element.select_one(selector)
                if elem:
                    text = elem.get_text(strip=True)
                    if 3 < len(text) < 200:
                        name = text
                        break
            
            # Fallback: First heading or strong element
            if not name:
                for tag in ['h1', 'h2', 'h3', 'h4', 'strong', 'b']:
                    elem = element.find(tag)
                    if elem:
                        text = elem.get_text(strip=True)
                        if 3 < len(text) < 200:
                            name = text
                            break
            
            if name:
                extracted['name'] = self._clean_text(name)
        
        # ========== PRICE ==========
        if 'price' in required_fields or not required_fields:
            price = None
            
            # Price-specific selectors
            price_selectors = [
                '[itemprop="price"]',
                '[class*="price"]',
                '[data-price]',
                '.sale-price', '.current-price',
                'span[class*="price"]',
            ]
            
            for selector in price_selectors:
                elem = element.select_one(selector)
                if elem:
                    # Try data attribute first
                    price_attr = elem.get('data-price') or elem.get('content')
                    if price_attr:
                        price = self._extract_number(price_attr)
                        if price:
                            break
                    
                    # Try text content
                    text = elem.get_text(strip=True)
                    price = self._extract_number(text)
                    if price:
                        break
            
            # Fallback: Look for currency symbols in any text
            if not price:
                text = element.get_text()
                price_patterns = [
                    r'₹\s*(\d+(?:,\d+)*(?:\.\d+)?)',  # Rupees
                    r'\$\s*(\d+(?:,\d+)*(?:\.\d+)?)',  # Dollars
                    r'(\d+(?:,\d+)*(?:\.\d+)?)\s*(?:rupees|rs|inr)',
                    r'price[:\s]+(\d+(?:,\d+)*(?:\.\d+)?)',
                ]
                for pattern in price_patterns:
                    match = re.search(pattern, text, re.IGNORECASE)
                    if match:
                        price = self._extract_number(match.group(1))
                        if price:
                            break
            
            if price and price > 0:
                extracted['price'] = float(price)
        
        # ========== RATING ==========
        if 'rating' in required_fields or not required_fields:
            rating = None
            
            rating_selectors = [
                '[itemprop="ratingValue"]',
                '[class*="rating"]',
                '[class*="star"]',
                '[data-rating]',
            ]
            
            for selector in rating_selectors:
                elem = element.select_one(selector)
                if elem:
                    # Try attributes
                    rating_attr = elem.get('data-rating') or elem.get('content') or elem.get('aria-label')
                    if rating_attr:
                        rating = self._extract_rating(rating_attr)
                        if rating:
                            break
                    
                    # Try text
                    text = elem.get_text(strip=True)
                    rating = self._extract_rating(text)
                    if rating:
                        break
            
            # Fallback: Look for rating patterns in text
            if not rating:
                text = element.get_text()
                rating_patterns = [
                    r'(\d+\.?\d*)\s*/\s*10',
                    r'(\d+\.?\d*)\s*out\s*of\s*10',
                    r'rating[:\s]+(\d+\.?\d*)',
                    r'(\d+\.?\d*)\s*stars?',
                ]
                for pattern in rating_patterns:
                    match = re.search(pattern, text, re.IGNORECASE)
                    if match:
                        try:
                            r = float(match.group(1))
                            if 0 <= r <= 10:
                                rating = r
                                break
                        except:
                            pass
            
            if rating is not None:
                extracted['rating'] = float(rating)
        
        # ========== DESCRIPTION ==========
        if 'description' in required_fields or not required_fields:
            description = None
            
            desc_selectors = [
                '[itemprop="description"]',
                '.description', '.summary', '.excerpt',
                '[class*="description"]', '[class*="summary"]',
                'p',
            ]
            
            for selector in desc_selectors:
                elem = element.select_one(selector)
                if elem:
                    text = elem.get_text(strip=True)
                    if 20 < len(text) < 2000:
                        description = text
                        break
            
            # Fallback: Get all paragraphs
            if not description:
                paragraphs = element.find_all('p')
                if paragraphs:
                    text = ' '.join([p.get_text(strip=True) for p in paragraphs[:3]])
                    if 20 < len(text) < 2000:
                        description = text
            
            if description:
                extracted['description'] = self._clean_text(description[:1500])
        
        # ========== SPECS (for products/tech) ==========
        if 'specs' in required_fields or not required_fields:
            specs = None
            
            specs_selectors = [
                '[class*="spec"]',
                '[class*="feature"]',
                '[class*="attribute"]',
                'ul[class*="spec"]', 'ul[class*="feature"]',
            ]
            
            for selector in specs_selectors:
                elem = element.select_one(selector)
                if elem:
                    # Get list items if it's a list
                    items = elem.find_all('li')
                    if items:
                        specs = ', '.join([li.get_text(strip=True) for li in items[:10]])
                    else:
                        specs = elem.get_text(strip=True)
                    
                    if specs and len(specs) > 10:
                        break
            
            if specs:
                extracted['specs'] = self._clean_text(specs[:1000])
        
        # ========== GENRES (for movies/books/games) ==========
        if 'genres' in required_fields or 'genre' in required_fields or not required_fields:
            genres = None
            
            # Try attributes first (itemprop, data-* attributes)
            for attr in ['itemprop', 'data-genre', 'data-genres']:
                elems = element.find_all(attrs={attr: True})
                for elem in elems:
                    attr_val = elem.get(attr, '').lower()
                    if 'genre' in attr_val or 'category' in attr_val:
                        genres = elem.get_text(strip=True)
                        if genres:
                            break
                if genres:
                    break
            
            # Try class-based selectors
            if not genres:
                genre_selectors = [
                    '[itemprop="genre"]',
                    '[class*="genre"]',
                    '[class*="category"]',
                    '[class*="tag"]',
                    'span[class*="type"]',
                    'a[href*="genre"]',
                ]
                
                for selector in genre_selectors:
                    elems = element.select(selector)
                    if elems:
                        genre_list = [e.get_text(strip=True) for e in elems[:5] if e.get_text(strip=True)]
                        if genre_list:
                            genres = ', '.join(genre_list)
                            break
            
            # Look for genre patterns in text
            if not genres:
                text = element.get_text()
                genre_patterns = [
                    r'genre[s]?[:\s]+([A-Za-z, ]+?)(?:\||•|$|\n)',
                    r'categor(?:y|ies)[:\s]+([A-Za-z, ]+?)(?:\||•|$|\n)',
                ]
                for pattern in genre_patterns:
                    match = re.search(pattern, text, re.IGNORECASE)
                    if match:
                        genres = match.group(1).strip()
                        if len(genres) < 100:  # Reasonable length
                            break
            
            if genres:
                extracted['genres'] = genres
                extracted['genre'] = genres  # Some use singular
        
        # ========== YEAR ==========
        if 'year' in required_fields or not required_fields:
            year = None
            
            # Try semantic tags first
            year_selectors = [
                '[itemprop="datePublished"]',
                '[itemprop="releaseDate"]',
                '[class*="year"]',
                '[class*="date"]',
                '[data-year]',
                'time',
            ]
            
            for selector in year_selectors:
                elem = element.select_one(selector)
                if elem:
                    # Try attributes
                    year_attr = elem.get('datetime') or elem.get('data-year') or elem.get('content')
                    if year_attr:
                        year_match = re.search(r'(19\d{2}|20\d{2})', str(year_attr))
                        if year_match:
                            year = year_match.group(1)
                            break
                    
                    # Try text
                    year_text = elem.get_text(strip=True)
                    year_match = re.search(r'(19\d{2}|20\d{2})', year_text)
                    if year_match:
                        year = year_match.group(1)
                        break
            
            # Fallback: Look for 4-digit year patterns in all text
            if not year:
                text = element.get_text()
                year_patterns = [
                    r'year[:\s]+(19\d{2}|20\d{2})',
                    r'released?[:\s]+(19\d{2}|20\d{2})',
                    r'\((19\d{2}|20\d{2})\)',  # (2024)
                    r'\b(19\d{2}|20\d{2})\b',  # Any standalone 4-digit year
                ]
                
                for pattern in year_patterns:
                    match = re.search(pattern, text)
                    if match:
                        year = match.group(1)
                        break
            
            if year:
                extracted['year'] = year
        
        # ========== AUTHOR/CREATOR ==========
        if 'author' in required_fields or not required_fields:
            author = None
            
            author_selectors = [
                '[itemprop="author"]',
                '[class*="author"]',
                '[class*="creator"]',
                '[rel="author"]',
            ]
            
            for selector in author_selectors:
                elem = element.select_one(selector)
                if elem:
                    author = elem.get_text(strip=True)
                    if 2 < len(author) < 100:
                        break
            
            if author:
                extracted['author'] = self._clean_text(author)
        
        return extracted
    
    def _is_valid_extraction(self, extracted: Dict[str, Any], required_fields: List[str]) -> bool:
        """
        UNIVERSAL VALIDATION: Accept any reasonable data
        
        Philosophy: Be permissive, let the confidence scoring filter quality later
        """
        if not extracted:
            return False
        
        # Count non-empty, non-trivial fields
        non_empty_fields = {}
        for k, v in extracted.items():
            if v and str(v).strip() and str(v).strip().lower() not in ['none', 'null', 'n/a', '']:
                non_empty_fields[k] = v
        
        # Need at least 1 field
        if len(non_empty_fields) == 0:
            return False
        
        # If we have required fields, check we have at least one
        if required_fields:
            has_required = any(field in non_empty_fields for field in required_fields)
            if not has_required:
                return False
        
        # If we have a name, validate it's not too generic
        if 'name' in non_empty_fields:
            name = str(non_empty_fields['name'])
            name_lower = name.lower().strip()
            
            # Reject extremely generic names
            too_generic = ['untitled', 'no name', 'product', 'item', 'test', 'sample']
            if name_lower in too_generic:
                return False
            
            # Reject very short names (likely not real)
            if len(name) < 2:
                return False
            
            # Reject names that are just numbers or symbols
            if name.replace(' ', '').isdigit() or not any(c.isalpha() for c in name):
                return False
        
        # Accept: We have at least 1 valid field, and if there's a name it's reasonable
        return True
    
    def _clean_text(self, text: str) -> str:
        """Clean and normalize text"""
        import re
        
        # Remove extra whitespace
        text = re.sub(r'\s+', ' ', text)
        
        # Remove special unicode characters but keep basic punctuation
        text = re.sub(r'[^\w\s\-.,!?:;()\'\"₹$€£¥]', '', text)
        
        # Trim
        text = text.strip()
        
        return text
    
    def _extract_number(self, text: str) -> Optional[float]:
        """Extract numeric value from text (handles currency, commas, etc.)"""
        import re
        
        # Remove currency symbols and commas
        cleaned = re.sub(r'[₹$€£¥,\s]', '', str(text))
        
        # Extract first number
        match = re.search(r'(\d+(?:\.\d+)?)', cleaned)
        if match:
            try:
                return float(match.group(1))
            except:
                pass
        
        return None
    
    def _extract_rating(self, text: str) -> Optional[float]:
        """Extract rating value (0-10 scale)"""
        import re
        
        # Extract number
        match = re.search(r'(\d+\.?\d*)', str(text))
        if match:
            try:
                rating = float(match.group(1))
                
                # Normalize to 0-10 scale
                if rating > 10:
                    rating = rating / 10  # e.g., 85 -> 8.5
                
                if 0 <= rating <= 10:
                    return rating
            except:
                pass
        
        return None
    
    def _extract_from_text(self, text: str, required_fields: List[str]) -> Dict[str, Any] | None:
        """Extract fields from unstructured text using enhanced heuristics"""
        import re
        
        extracted = {}
        text_lower = text.lower()
        lines = [line.strip() for line in text.split("\n") if line.strip()]
        
        # Extract name (usually first line, or before colon/dash, or in quotes)
        if "name" in required_fields or not required_fields:
            name = None
            
            # Strategy 1: First line if it's short and looks like a title
            if lines:
                first_line = lines[0]
                # Check if it looks like a title (not too long, not all caps, has letters)
                if (len(first_line) < 100 and 
                    len(first_line) > 2 and 
                    any(c.isalpha() for c in first_line) and
                    not first_line.isupper()):
                    name = first_line
            
            # Strategy 2: Look for patterns like "Name: ..." or "Title: ..."
            if not name:
                name_patterns = [
                    r'(?:name|title|anime)[:\s]+([^\n:]+)',
                    r'"([^"]+)"',  # Quoted text
                    r"'([^']+)'",  # Single quoted text
                ]
                for pattern in name_patterns:
                    match = re.search(pattern, text_lower, re.IGNORECASE)
                    if match:
                        candidate = match.group(1).strip()
                        if 2 < len(candidate) < 100:
                            name = candidate
                            break
            
            # Strategy 3: Extract from HTML-like patterns (h1, h2, strong tags)
            if not name and lines:
                # Look for lines that might be titles (short, capitalized words)
                for line in lines[:5]:
                    words = line.split()
                    if 1 <= len(words) <= 5 and len(line) < 80:
                        # Check if it's title-like (starts with capital, has letters)
                        if line[0].isupper() and any(c.isalpha() for c in line):
                            name = line
                            break
            
            if name:
                extracted["name"] = name.strip()
        
        # Extract rating (look for patterns like "8.5", "rating: 9", etc.)
        if "rating" in required_fields or not required_fields:
            rating_patterns = [
                r'rating[:\s]+(\d+\.?\d*)',
                r'score[:\s]+(\d+\.?\d*)',
                r'(\d+\.?\d*)\s*/\s*10',
                r'(\d+\.?\d*)\s*out\s*of\s*10',
                r'(\d+\.?\d*)\s*★',
                r'(\d+\.?\d*)\s*stars?',
                r'imdb[:\s]+(\d+\.?\d*)',
                r'mal[:\s]+(\d+\.?\d*)',
            ]
            for pattern in rating_patterns:
                match = re.search(pattern, text_lower)
                if match:
                    try:
                        rating = float(match.group(1))
                        # Normalize: if rating > 10, divide by 10 (e.g., 85 -> 8.5)
                        if rating > 10:
                            rating = rating / 10
                        if 0 <= rating <= 10:
                            extracted["rating"] = rating
                            break
                    except:
                        pass
        
        # Extract description (usually longer text, after name/rating)
        if "description" in required_fields or not required_fields:
            description = None
            
            # Strategy 1: Look for "description:" or "summary:" patterns
            desc_patterns = [
                r'(?:description|summary|plot|synopsis)[:\s]+([^\n]+(?:\n[^\n]+){0,5})',
            ]
            for pattern in desc_patterns:
                match = re.search(pattern, text_lower, re.IGNORECASE | re.DOTALL)
                if match:
                    candidate = match.group(1).strip()
                    if 20 < len(candidate) < 2000:
                        description = candidate
                        break
            
            # Strategy 2: Use longest paragraph/sentence after name
            if not description and lines:
                # Skip first few lines (likely name/title), get rest
                content_lines = lines[1:] if len(lines) > 1 else lines
                if content_lines:
                    # Join lines and take reasonable length
                    full_text = " ".join(content_lines)
                    if 50 < len(full_text) < 2000:
                        description = full_text[:1500]  # Limit length
                    elif len(full_text) >= 2000:
                        # Take first substantial paragraph
                        sentences = re.split(r'[.!?]\s+', full_text)
                        description = ". ".join(sentences[:3])  # First 3 sentences
            
            if description:
                extracted["description"] = description.strip()
        
        # Only return if we extracted at least one field
        return extracted if extracted else None
    
    def _extract_from_table(
        self,
        table,
        required_fields: List[str],
    ) -> List[ExtractedRecord]:
        """
        UNIVERSAL: Extract records from ANY HTML table structure
        
        Works with or without headers, any column layout
        """
        
        records = []
        
        # Find ALL rows (header and data)
        all_rows = table.find_all("tr")
        if not all_rows:
            return records
        
        # Try to identify header row (usually first row or contains <th>)
        headers = []
        data_rows = all_rows
        
        # Check if first row is header
        first_row_cells = all_rows[0].find_all(["th", "td"])
        if all_rows[0].find_all("th") or len(first_row_cells) > 1:
            # Likely a header row
            headers = [cell.get_text(strip=True).lower() for cell in first_row_cells]
            data_rows = all_rows[1:]  # Skip header
        
        # Extract data from each row
        for row_idx, row in enumerate(data_rows):
            cells = row.find_all(["td", "th"])
            if not cells:  # Need at least 1 cell (FIXED: was requiring 2)
                continue
            
            # Get all cell texts
            all_cell_texts = [c.get_text(strip=True) for c in cells]
            combined_text = ' | '.join(all_cell_texts)  # For multi-column analysis
            
            # Strategy 1: If we have headers, map cells to headers
            if headers and len(cells) <= len(headers) and len(headers) >= 2:
                row_data = {}
                for i, cell in enumerate(cells):
                    if i < len(headers):
                        row_data[headers[i]] = cell.get_text(strip=True)
                
                extracted = self._extract_fields_from_dict(row_data, required_fields)
            
            # Strategy 2: No headers OR single column - smart extraction
            else:
                extracted = {}
                
                # ALWAYS extract from first cell (name/title)
                if cells:
                    name_text = cells[0].get_text(strip=True)
                    
                    # Extract year from name if format is "Title (YYYY)"
                    import re
                    year_in_name = re.search(r'\((\d{4})\)', name_text)
                    if year_in_name:
                        extracted['year'] = year_in_name.group(1)
                        # Clean name (remove year)
                        name_text = re.sub(r'\s*\(\d{4}\)\s*', '', name_text).strip()
                    
                    if len(name_text) > 2:
                        extracted['name'] = name_text
                
                # Extract from ALL cells (even if single column)
                # Look for year in any cell (if not already extracted from name)
                if 'year' not in extracted and ('year' in required_fields or not required_fields):
                    for cell_text in all_cell_texts:
                        year_match = self._extract_year_from_text(cell_text)
                        if year_match:
                            extracted['year'] = year_match
                            break
                
                # Look for rating in any cell or column
                if 'rating' in required_fields or not required_fields:
                    # Check each cell individually
                    for cell_text in all_cell_texts:
                        rating = self._extract_rating_from_text(cell_text)
                        if rating:
                            extracted['rating'] = rating
                            break
                
                # Description from longer cells (2nd column onwards, or 1st if long)
                if 'description' in required_fields or not required_fields:
                    for i, cell_text in enumerate(all_cell_texts):
                        # Skip first cell unless it's the only one and is long
                        if i == 0 and len(cells) > 1:
                            continue
                        if 30 < len(cell_text) < 2000:
                            extracted['description'] = cell_text[:1500]
                            break
                
                # Extract genres from any cell
                if 'genres' in required_fields or 'genre' in required_fields or not required_fields:
                    genres = self._extract_genres_from_text(combined_text)
                    if genres:
                        extracted['genres'] = genres
                        extracted['genre'] = genres
                
                # Try to infer other fields from column positions (common patterns)
                if len(cells) >= 3:
                    # Common pattern: Column 1=Title, 2=Year, 3=Rating, 4=Genres
                    if 'year' not in extracted and len(cells[1].get_text(strip=True)) == 4:
                        year_maybe = self._extract_year_from_text(cells[1].get_text(strip=True))
                        if year_maybe:
                            extracted['year'] = year_maybe
                    
                    if 'rating' not in extracted:
                        rating_maybe = self._extract_rating_from_text(cells[2].get_text(strip=True))
                        if rating_maybe:
                            extracted['rating'] = rating_maybe
            
            # Only add if we extracted something valid
            if extracted and self._is_valid_extraction(extracted, required_fields):
                records.append(
                    ExtractedRecord(
                        fields=extracted,
                        source_url="",  # Will be set by caller
                        source_name="",
                        extraction_method="html_table",
                    )
                )
        
        return records
    
    def _extract_year_from_text(self, text: str) -> Optional[str]:
        """Extract 4-digit year from text"""
        import re
        match = re.search(r'\b(19\d{2}|20\d{2})\b', text)
        return match.group(1) if match else None
    
    def _extract_rating_from_text(self, text: str) -> Optional[float]:
        """Extract rating from text"""
        import re
        # Look for patterns like "8.5", "8.5/10", "85%"
        patterns = [
            r'(\d+\.?\d*)\s*/\s*10',
            r'(\d+\.?\d*)%',
            r'^(\d+\.?\d*)$',  # Just a number
        ]
        for pattern in patterns:
            match = re.search(pattern, text.strip())
            if match:
                try:
                    val = float(match.group(1))
                    if pattern.endswith('%'):
                        val = val / 10  # 85% -> 8.5
                    elif val > 10:
                        val = val / 10  # 85 -> 8.5
                    if 0 <= val <= 10:
                        return val
                except:
                    pass
        return None
    
    def _extract_genres_from_text(self, text: str) -> Optional[str]:
        """Extract genres from text"""
        import re
        # Common genre words
        genre_keywords = [
            'action', 'adventure', 'comedy', 'drama', 'horror', 'thriller',
            'sci-fi', 'fantasy', 'romance', 'documentary', 'animation',
            'crime', 'mystery', 'western', 'musical', 'war', 'historical'
        ]
        
        text_lower = text.lower()
        found_genres = [g for g in genre_keywords if g in text_lower]
        
        if found_genres:
            return ', '.join(found_genres[:3])  # Max 3 genres
        
        return None
    
    async def _collect_with_llm(
        self,
        source: FilteredCandidateSource,
        required_fields: List[str],
        max_records: int,
        query: str = "",
    ) -> List[ExtractedRecord]:
        """Extract data from unstructured HTML using LLM"""
        
        from core.model_mesh import get_model_mesh
        
        try:
            # Fetch HTML content
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.get(
                    source.source.url,
                    headers={"User-Agent": settings.playwright_user_agent},
                )
                content = response.text
            
            # Extract main content (remove scripts, styles, etc.)
            soup = BeautifulSoup(content, "lxml")
            
            # Remove unwanted elements
            for element in soup.find_all(["script", "style", "nav", "footer", "header", "aside"]):
                element.decompose()
            
            # Get main content
            main_content = soup.find("main") or soup.find("article") or soup.find("body")
            if main_content:
                text_content = main_content.get_text(separator="\n", strip=True)
            else:
                text_content = soup.get_text(separator="\n", strip=True)
            
            # Limit content length (LLM context window)
            if len(text_content) > 8000:
                text_content = text_content[:8000] + "..."
            
            # Build prompt for LLM extraction (GENERIC - not domain-specific)
            fields_str = ", ".join(required_fields) if required_fields else "all relevant fields"
            prompt = f"""You are a data extraction assistant. Extract structured data from the following article.
            
REQUIRED FIELDS: {fields_str}
MAXIMUM RECORDS: {max_records}
USER QUERY: {query}

Article content:
{text_content}

INSTRUCTIONS:
1. Extract ONLY data that matches the user query: "{query}"
2. Return a valid JSON array of objects
3. Each object MUST have the required fields: {fields_str}
4. IMPORTANT: Extract the specific URL/link for each item if available in the text/attributes.
5. Only include actual data from the article, NO placeholder values
6. If a field contains a number, return it as a number (not string)
7. Keep descriptions concise (1-3 sentences)

Return ONLY the JSON array, no other text:
[
  {{"{required_fields[0] if required_fields else 'field1'}": "value1", "url": "http://..."}},
  ...
]"""
            
            # Call EC2 LLM
            model_mesh = get_model_mesh()
            result = await model_mesh.route(
                task_type="generate",
                payload={
                    "prompt": prompt,
                    "max_tokens": 2000,
                    "temperature": 0.3,
                },
            )
            
            llm_response = result["result"]
            
            # Parse JSON from response
            # Try to extract JSON array from response
            import re
            json_match = re.search(r'\[.*\]', llm_response, re.DOTALL)
            if json_match:
                json_str = json_match.group(0)
                data = json.loads(json_str)
                
                records = []
                for item in data[:max_records]:
                    if isinstance(item, dict):
                        extracted = self._extract_fields_from_dict(item, required_fields)
                        if extracted:
                            records.append(
                                ExtractedRecord(
                                    fields=extracted,
                                    source_url=source.source.url,
                                    source_name=source.source.name,
                                    extraction_method="llm_extraction",
                                )
                            )
                
                return records
            
        except Exception as e:
            logger.warning("llm_extraction_failed", url=source.source.url, error=str(e))
        
        return []
    
    async def _collect_with_playwright(
        self,
        source: FilteredCandidateSource,
        required_fields: List[str],
        max_records: int,
    ) -> List[ExtractedRecord]:
        """Extract from JS-rendered page using Playwright"""
        
        async with self.playwright_semaphore:
            try:
                async with async_playwright() as p:
                    browser = await p.chromium.launch(
                        headless=settings.playwright_headless,
                    )
                    page = await browser.new_page()
                    
                    await page.goto(
                        source.source.url,
                        wait_until="networkidle",
                        timeout=settings.playwright_timeout,
                    )
                    
                    # Wait for content to load
                    await asyncio.sleep(2)
                    
                    # Extract page content
                    content = await page.content()
                    await browser.close()
                
                # Parse with BeautifulSoup
                soup = BeautifulSoup(content, "lxml")
                
                # Try table extraction
                records = []
                tables = soup.find_all("table")
                for table in tables:
                    table_records = self._extract_from_table(table, required_fields)
                    records.extend(table_records[:max_records - len(records)])
                    if len(records) >= max_records:
                        break
                
                # Add source info
                for record in records:
                    record.source_url = source.source.url
                    record.source_name = source.source.name
                    record.extraction_method = "playwright"
                
                return records
                
            except PlaywrightTimeout:
                logger.warning("playwright_timeout", url=source.source.url)
                return []
            except Exception as e:
                logger.error("playwright_error", url=source.source.url, error=str(e))
                return []
    
    def _extract_fields_from_dict(
        self,
        data: Dict[str, Any],
        required_fields: List[str],
    ) -> Dict[str, Any]:
        """Extract only required fields from data dictionary with field mapping"""
        import re
        
        extracted = {}
        
        # Universal field mapping (NOT domain-specific)
        # Maps user field names to common property names in various schemas
        field_mapping = {
            # Common name/title fields
            "name": ["name", "title", "headline", "@name", "itemName", "productName", "label", "model"],
            "title": ["title", "name", "headline", "@title", "heading"],
            
            # Common description fields
            "description": ["description", "summary", "abstract", "text", "@description", "body", "content", "details"],
            
            # E-commerce product fields
            "specs": [
                "specs", "specifications", "features", "technicalSpecification", 
                "additionalProperty", "properties", "attributes", "details",
                "description",  # Fallback to description if no specs
            ],
            "features": ["features", "specs", "specifications", "highlights", "keyFeatures"],
            
            # Common numeric fields
            "rating": ["rating", "ratingValue", "aggregateRating", "score", "@rating", "stars", "reviewRating"],
            "price": [
                "price", "cost", "amount", "value", "priceAmount",
                "offers.price", "offers.lowPrice", "priceSpecification.price",
                "lowPrice", "highPrice",
            ],
            "count": ["count", "quantity", "number", "total", "stock", "availability"],
            
            # Common date fields
            "date": ["date", "datePublished", "publishedAt", "createdAt", "timestamp", "releaseDate"],
            
            # Common identifier fields
            "id": ["id", "@id", "identifier", "uuid", "key", "sku", "gtin", "mpn"],
            
            # Common category fields
            "category": ["category", "genre", "type", "classification", "tag", "brand", "manufacturer"],
            
            # Common author/creator fields
            "author": ["author", "creator", "by", "publisher", "vendor", "brand", "manufacturer"],
            
            # Common URL fields
            "url": ["url", "link", "href", "@url", "webpage", "itemUrl"],
            
            # Common image fields
            "image": ["image", "thumbnail", "picture", "photo", "@image", "imageUrl", "thumbnailUrl"],
        }
        
        for field in required_fields:
            value = None
            
            # Try direct field access first
            value = self._get_nested_value(data, field)
            
            # If not found, try mapped fields
            if value is None and field in field_mapping:
                for mapped_field in field_mapping[field]:
                    value = self._get_nested_value(data, mapped_field)
                    if value is not None:
                        break
            
            # Post-process the value
            if value is not None:
                # Handle rating (extract number from objects)
                if field == "rating":
                    if isinstance(value, dict):
                        # Handle aggregateRating objects
                        value = value.get("ratingValue") or value.get("value") or value.get("rating")
                    if isinstance(value, str):
                        # Extract number from string
                        match = re.search(r'(\d+\.?\d*)', value)
                        if match:
                            value = float(match.group(1))
                    try:
                        value = float(value)
                        if value > 10:
                            value = value / 10  # Normalize 85 -> 8.5
                    except:
                        continue  # Invalid rating
                
                # Handle price (extract number from objects/strings)
                elif field == "price":
                    # If no direct price but we have offers, try to extract from offers
                    if value is None and "offers" in data:
                        offers_data = data.get("offers")
                        if isinstance(offers_data, dict):
                            value = (
                                offers_data.get("price") or
                                offers_data.get("lowPrice") or
                                offers_data.get("value")
                            )
                        elif isinstance(offers_data, list) and len(offers_data) > 0:
                            offer = offers_data[0]
                            if isinstance(offer, dict):
                                value = offer.get("price") or offer.get("lowPrice")
                    
                    # Handle nested offers object
                    if isinstance(value, dict):
                        value = (
                            value.get("price") or 
                            value.get("lowPrice") or 
                            value.get("value") or
                            value.get("priceAmount")
                        )
                    # Handle array of offers (take first)
                    elif isinstance(value, list) and len(value) > 0:
                        offer = value[0]
                        if isinstance(offer, dict):
                            value = offer.get("price") or offer.get("lowPrice")
                        else:
                            value = offer
                    
                    # Extract numeric value from string (handle currency symbols)
                    if isinstance(value, str):
                        # Remove currency symbols and extract number
                        clean = re.sub(r'[₹$€£,]', '', value)
                        match = re.search(r'(\d+\.?\d*)', clean)
                        if match:
                            value = float(match.group(1))
                    
                    # Convert to float
                    try:
                        value = float(value)
                    except:
                        continue  # Invalid price
                
                # Handle specs (convert to string if object/array)
                elif field == "specs" or field == "features":
                    if isinstance(value, dict):
                        # Convert dict to readable string
                        specs_parts = []
                        for k, v in value.items():
                            if isinstance(v, (str, int, float)):
                                specs_parts.append(f"{k}: {v}")
                        if specs_parts:
                            value = "; ".join(specs_parts[:10])  # Limit to 10 specs
                        else:
                            continue
                    elif isinstance(value, list):
                        # Handle array of specs/features
                        if all(isinstance(item, str) for item in value):
                            value = "; ".join(value[:10])  # Join and limit
                        elif all(isinstance(item, dict) for item in value):
                            # Extract key properties from dict array
                            specs_parts = []
                            for item in value[:10]:
                                name = item.get("name") or item.get("propertyID") or ""
                                val = item.get("value") or item.get("description") or ""
                                if name and val:
                                    specs_parts.append(f"{name}: {val}")
                            if specs_parts:
                                value = "; ".join(specs_parts)
                            else:
                                continue
                        else:
                            continue
                    
                    if isinstance(value, str):
                        value = value.strip()
                        # Skip if too short
                        if len(value) < 10:
                            continue
                        # Truncate if too long
                        if len(value) > 2000:
                            value = value[:2000] + "..."
                    else:
                        continue
                
                # Handle description (clean up if too short/long)
                elif field == "description":
                    if isinstance(value, str):
                        value = value.strip()
                        # Skip if too short (likely placeholder)
                        if len(value) < 20:
                            continue
                        # Truncate if too long
                        if len(value) > 1500:
                            value = value[:1500] + "..."
                    else:
                        continue  # Not a string
                
                # Handle name (clean up)
                elif field == "name":
                    if isinstance(value, str):
                        value = value.strip()
                        # Skip if too short or too long (likely not a name)
                        if len(value) < 2 or len(value) > 200:
                            continue
                    else:
                        continue
                
                extracted[field] = value
        
        # If no required fields specified, return all
        if not required_fields:
            extracted = data
        
        # Only return if we have meaningful data
        return extracted if extracted else None
    
    def _get_nested_value(self, data: Dict, key_path: str) -> Any:
        """Get value from nested dict using dot notation (e.g., 'user.name')"""
        
        keys = key_path.split(".")
        value = data
        
        for key in keys:
            if isinstance(value, dict):
                value = value.get(key)
                if value is None:
                    return None
            else:
                return None
        
        return value