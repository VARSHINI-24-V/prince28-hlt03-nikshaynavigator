from nikshaynavigator.config import get_settings
from nikshaynavigator.ingest.project_pool import EmbeddingProjectPool


def main():
    settings = get_settings()
    pool = EmbeddingProjectPool(settings)

    print("Embedding project availability:")
    for project_id, state in pool.status().items():
        print(
            f"Project {project_id}: "
            f"configured={bool(pool.projects[project_id].api_key)}, "
            f"available={state['available']}, "
            f"RPM={pool.projects[project_id].rpm}, "
            f"TPM={pool.projects[project_id].tpm}"
        )


if __name__ == "__main__":
    main()
