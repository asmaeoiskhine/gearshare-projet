from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration du backend, lue dans les variables d'environnement.

    `database_url` et `jwt_secret` n'ont pas de valeur par défaut : si l'une
    manque, le backend refuse de démarrer avec un message clair, plutôt que de
    tourner avec un secret connu de tous.
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    test_database_url: str | None = None
    sql_echo: bool = False
    jwt_secret: str
    jwt_expire_minutes: int = 60


settings = Settings()
