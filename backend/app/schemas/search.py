from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2_000)
    limit: int = Field(default=8, ge=1, le=20)


class SearchHitResponse(BaseModel):
    chunk_id: int
    file_path: str
    symbol_name: str | None
    symbol_type: str
    parent_name: str | None
    language: str
    start_line: int
    end_line: int
    code_content: str
    score: float
    semantic_score: float
    keyword_score: float
    hybrid_score: float
    semantic_similarity: float
    rerank_score: float | None


class SearchResponse(BaseModel):
    repository_id: int
    query: str
    items: list[SearchHitResponse]
