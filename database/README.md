# Database ownership

The production database and schema are owned by the existing OneCore backend/database project.

This frontend repository must not create a parallel schema, migration history or direct browser-to-database access path. Database changes must be made through the backend's approved migration process, reviewed for tenant isolation, and deployed with backups and rollback guidance.

The browser must access business data only through authenticated, authorized OneCore APIs.
