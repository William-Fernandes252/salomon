# Lean Single-AZ AWS Infrastructure (`infra/terraform/`)

Placeholder for Terraform modules deploying Salomon's lean single-AZ AWS SaaS topology (Section 7.2 of [c4-architecture-document.md](../../docs/c4-architecture-document.md)):

- CloudFront + S3 static origin for `apps/web`
- Single-AZ VPC + ALB + ECS Fargate (`apps/api`, `apps/worker`, 5 Streamable HTTP MCP tasks)
- Amazon EventBridge scheduled trigger for `apps/worker --once`
- Single-AZ RDS PostgreSQL 16 (KMS-encrypted, RLS enabled)
- Single-node Valkey 8 cache & rate limiter
- Amazon S3 (`public/` filings & Parquet snapshots + `workspaces/{workspace_id}/` Private Documents)
- AWS Secrets Manager, AWS KMS (`ee/` envelope-encrypted BYOK), and AWS Bedrock failover IAM roles
