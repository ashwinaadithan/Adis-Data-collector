from pydantic import BaseModel, Field, HttpUrl, validator
from typing import Optional, List, Dict, Any
import re

class BaseItemSchema(BaseModel):
    """Base schema for all extracted items"""
    name: str = Field(..., min_length=1, description="Name or title of the item")
    url: Optional[str] = Field(None, description="Source URL")
    description: Optional[str] = Field(None, description="Description of the item")
    
    @validator('description')
    def clean_description(cls, v):
        if v:
            # Remove common boilerplate
            boilerplate = ["Add to cart", "Read more", "Copyright", "All rights reserved"]
            for phrase in boilerplate:
                v = v.replace(phrase, "")
            return v.strip()
        return v

class ProductSchema(BaseItemSchema):
    """Strict schema for products"""
    price: Optional[float] = Field(None, description="Numeric price value")
    currency: str = Field("USD", description="Currency code")
    sku: Optional[str] = None
    brand: Optional[str] = None
    rating: Optional[float] = Field(None, ge=0, le=5)
    specs: Dict[str, Any] = Field(default_factory=dict)
    images: List[str] = Field(default_factory=list)
    
    @validator('price', pre=True)
    def parse_price(cls, v):
        if isinstance(v, str):
            # Remove currency symbols and commas
            clean = re.sub(r'[^\d.]', '', v)
            try:
                return float(clean)
            except ValueError:
                return None
        return v

class ArticleSchema(BaseItemSchema):
    """Strict schema for articles/blog posts"""
    author: Optional[str] = None
    published_date: Optional[str] = None
    content: Optional[str] = None
    tags: List[str] = Field(default_factory=list)

class JobSchema(BaseItemSchema):
    """Strict schema for job postings"""
    company: Optional[str] = None
    location: Optional[str] = None
    salary_range: Optional[str] = None
    job_type: Optional[str] = None  # Full-time, Part-time
