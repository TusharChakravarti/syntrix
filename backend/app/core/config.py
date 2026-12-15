from pydantic_settings import BaseSettings,SettingsConfigDict 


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


    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"

    )

settings = Settings()