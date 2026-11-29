# ADR-0004: Use PostgreSQL and Supabase Storage for Persistence

- **Status:** Accepted

## Context
Confirmed meetings produce two kinds of data: structured relational records (meetings, minutes metadata, workspaces) and unstructured binary/text artifacts (audio recordings, uploaded docs, exported files). We need reliable persistence without managing database servers ourselves.

## Decision
- **Database:** **PostgreSQL** hosted on Supabase, accessed via SQLAlchemy (`psycopg`).
- **Object Storage:** **Supabase Storage** for storing confirmed meeting folders and binary/file artifacts.

## Alternatives Considered
- **Local SQLite + local disk only:** Simple, but lacks cloud backup and cross-device access (kept only for offline unit tests and unconfirmed active sessions in `data/`).
- **NoSQL (MongoDB / Firebase):** Less natural fit for structured relational queries (e.g., workspace-to-meeting relations) and splits DB/storage across tools.
- **AWS S3 + RDS:** More configuration and billing overhead than needed for a course project.

## Consequences
- **(+)** Strong relational integrity in PostgreSQL while keeping the database lean by offloading large files to object storage.
- **(+)** Single managed platform (Supabase) with a generous free tier for both DB and storage.
- **(-)** Coupled to Supabase Storage SDK and requires internet access to save/load confirmed meetings.
