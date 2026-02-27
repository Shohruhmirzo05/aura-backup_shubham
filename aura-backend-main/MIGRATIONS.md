# Database Migrations Guide

## Overview

This project uses Alembic for database schema migrations. All schema changes should be tracked through migrations rather than direct database modifications.

## Initial Setup

1. **Install dependencies:**

   ```bash
   pip install -r requirements.txt
   ```

2. **Configure database:**
   - Ensure `.env` file has correct `DATABASE_URL`
   - Example: `DATABASE_URL=postgresql://postgres:password@localhost:5432/aura_db`

## Common Commands

### Apply migrations (upgrade to latest)

```bash
alembic upgrade head
```

### Revert last migration

```bash
alembic downgrade -1
```

### View migration history

```bash
alembic history
```

### View current migration version

```bash
alembic current
```

## Creating New Migrations

### Auto-generate migration from model changes

```bash
alembic revision --autogenerate -m "description of changes"
```

### Create empty migration (for data migrations)

```bash
alembic revision -m "description"
```

## Migration Best Practices

1. **Always review auto-generated migrations** before applying
2. **Test migrations on development database first**
3. **Include both upgrade() and downgrade() functions**
4. **Never modify existing migrations** - create new ones instead
5. **Use meaningful migration messages**

## Index Strategy

### Single Column Indexes

- `user_id` - Fast user lookups
- `status` - Filter by job status
- `created_at` - Sorting and date filters
- `timeout_at` - Monitor worker queries

### Composite Indexes (Multi-column)

- `(user_id, created_at)` - User's recent jobs
- `(user_id, status, created_at)` - Studio history queries
- `(status, timeout_at)` - Find stuck jobs
- `(type, status)` - Type-specific status queries

### When to Add Indexes

- ✅ Columns in WHERE clauses
- ✅ Columns in ORDER BY
- ✅ Foreign keys
- ✅ Frequently joined columns
- ❌ Small tables (<1000 rows)
- ❌ Columns with low cardinality (few unique values)
- ❌ Frequently updated columns

## Troubleshooting

### Migration fails with "relation already exists"

```bash
# Mark migration as applied without running it
alembic stamp head
```

### Reset to fresh state (⚠️ DESTROYS DATA)

```bash
# Drop all tables
alembic downgrade base
# Recreate from scratch
alembic upgrade head
```

### Check if migrations are in sync

```bash
alembic check
```

## Production Deployment

1. **Backup database first**
2. **Test migrations on staging**
3. **Run during maintenance window:**
   ```bash
   alembic upgrade head
   ```
4. **Verify application works**
5. **Monitor performance**

## Docker Integration

If using Docker Compose, migrations run automatically on container startup (if configured in entrypoint).

Manual migration in Docker:

```bash
docker-compose exec api alembic upgrade head
```
