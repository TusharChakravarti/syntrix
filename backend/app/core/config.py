from pydantic_settings import BaseSettings,SettingsConfigDict 
from pydantic import SecretStr

class Settings(BaseSettings):
    app_name: str = "Syntrix"
    app_version:str = "1.0.0"
    debug:bool = False
    #PostgreSQL
    database_url:str

    # GitHub App
    github_app_id:int
    github_private_key_path:str

    # Neo4j
    neo4j_uri:str = "bolt://localhost:7687"
    neo4j_username: str = "neo4j"
    neo4j_password: str = "syntrix_dev_password"

    # Voyage AI Embeddings
    voyage_api_key: SecretStr | None = None
    voyage_model: str = "voyage-code-4"
    voyage_embedding_dimension: int = 1024
    voyage_batch_size: int = 32
    voyage_timeout_seconds: int = 60
    voyage_max_retries: int = 3


    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"

    )

settings = Settings()