from neo4j import AsyncDriver,AsyncGraphDatabase,AsyncSession

from app.core.config import settings

_driver : AsyncDriver | None = None


async def connect_neo4j()->None:
      """
    Create the shared Neo4j driver and verify connectivity.
    Call this once during FastAPI application startup.
    """
      global _driver

      if _driver is not None:
            return

      driver = AsyncGraphDatabase.driver(
             settings.neo4j_uri,
        auth=(
            settings.neo4j_username,
            settings.neo4j_password,
        ),
      )

      try:
            await driver.verify_connectivity()

      except Exception:
        await driver.close()
        raise

      _driver = driver

async def close_neo4j() -> None:
      """
    Close the shared Neo4j driver during application shutdown.
    """
      global _driver

      if _driver is not None:
           await _driver.close()
           _driver = None

def get_neo4j_driver() -> AsyncDriver:
       """
    Return the initialized Neo4j driver.
    """
       if _driver is None:
                    raise RuntimeError(
            "Neo4j driver is not initialized. "
            "Call connect_neo4j() during application startup."
        )
       return _driver

async def get_neo4j_session():
        """
    Create a Neo4j session.

    The caller is responsible for closing the session.
    """
        driver = get_neo4j_driver()

        return driver.session()

      

  
     

     
    

