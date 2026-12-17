from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration du backend, lue dans les variables d'environnement.

    `database_url` n'a pas de valeur par défaut : si elle manque,
    le backend refuse de démarrer avec un message clair.
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    test_database_url: str | None = None
    sql_echo: bool = False


settings = Settings()
