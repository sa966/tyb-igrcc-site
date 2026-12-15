env "local" {
  url = getenv("DB_URL")
  src = "file://schema/01-schema.sql"
  dev = "docker://postgres/17/dev?search_path=public"
  migration {
    dir = "file://migrations"
  }
}

env "dev" {
  url = getenv("DB_URL")
  src = "file://schema/01-schema.sql"
  dev = "docker://postgres/17/dev?search_path=public"
  migration {
    dir = "file://migrations"
  }
}

env "staging" {
  url = getenv("DB_URL")
  src = "file://schema/01-schema.sql"
  dev = "docker://postgres/17/dev?search_path=public"
  migration {
    dir = "file://migrations"
  }
}

env "prod" {
  url = getenv("DB_URL")
  src = "file://schema/01-schema.sql"
  dev = "docker://postgres/17/dev?search_path=public"
  migration {
    dir = "file://migrations"
  }
}
