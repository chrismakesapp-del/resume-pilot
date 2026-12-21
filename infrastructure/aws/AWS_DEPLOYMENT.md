# ResumePilot AI — AWS Production Deployment Guide

## 1. Recommended AWS Architecture

| Component | AWS Service | Configuration |
|---|---|---|
| **Web Dashboard (`apps/web`)** | Amazon ECS Fargate (or Amplify) behind ALB | TLS 1.3 via ACM, private subnets, auto-scaling |
| **FastAPI Backend (`services/api`)** | Amazon ECS Fargate behind ALB | Private subnets, health check `GET /health`, IAM task role |
| **Celery Workers** | Amazon ECS Fargate Service | Dedicated task definition running Playwright Chromium + Celery worker |
| **Relational Database** | Amazon RDS PostgreSQL 16 (Multi-AZ) | Encrypted at rest (KMS), automated backups, private DB subnet group |
| **Queue & Rate Limiter** | Amazon ElastiCache for Redis 7 | In-transit TLS + auth token, private subnet |
| **Private Document Storage** | Amazon S3 | Block All Public Access, SSE-KMS (`S3_SSE_MODE=aws:kms`), versioning enabled, lifecycle rules |
| **Secrets Management** | AWS Secrets Manager | Stores `JWT_SECRET_KEY`, `DATABASE_URL`, `GROK_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` |
| **Observability** | Amazon CloudWatch Logs & Metrics | Structured JSON logs with zero PII/resume content |

## 2. IAM Least-Privilege Policy for ECS Task Role (S3 Access)

Never embed static AWS access keys in ECS containers. Attach an IAM Task Role scoped exclusively to your private bucket:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["s3:PutObject", "s3:GetObject", "s3:DeleteObject", "s3:ListBucket"],
      "Resource": [
        "arn:aws:s3:::resumepilot-prod-assets",
        "arn:aws:s3:::resumepilot-prod-assets/accounts/*"
      ]
    }
  ]
}
```

## 3. Production Deployment Steps

1. **Build & Push Container Images to ECR**:
   ```bash
   docker build -f infrastructure/docker/api.Dockerfile -t $ECR_URI/resumepilot-api:latest .
   docker build -f infrastructure/docker/worker.Dockerfile -t $ECR_URI/resumepilot-worker:latest .
   docker build -f infrastructure/docker/web.Dockerfile --build-arg NEXT_PUBLIC_API_URL=https://api.yourdomain.com/api/v1 -t $ECR_URI/resumepilot-web:latest .
   ```
2. **Run Database Migrations**:
   Execute a one-off ECS task running `alembic upgrade head` against Amazon RDS PostgreSQL 16 (this creates all 24 tables and PostgreSQL GIN full-text search indexes).
3. **Configure Secrets & Environment**:
   Set `APP_ENV=production`, `STORAGE_PROVIDER=s3`, `S3_ENDPOINT_URL=""`, `S3_SSE_MODE=aws:kms`, `CELERY_EXECUTION_MODE=celery`, `LLM_PROVIDER=grok`, and inject secrets from AWS Secrets Manager (see `ecs-task-definition.json`).
4. **Update CORS Allowlist**:
   Set `CORS_ORIGINS=https://app.yourdomain.com` and publish the Chrome extension ID in the Chrome Web Store.
