# Serverless AWS Deployment

This project is configured for:

- Frontend: S3 + CloudFront
- Backend: API Gateway HTTP API + Lambda container image
- Indexing: SQS + Lambda worker
- Database: RDS PostgreSQL with pgvector

## Prerequisites

- AWS CLI configured
- AWS SAM CLI installed
- Docker running for `sam build`
- An RDS PostgreSQL instance that supports `pgvector`
- A database user that can run `CREATE EXTENSION IF NOT EXISTS vector`

## 1. Create RDS Postgres

Create an RDS PostgreSQL database and make sure Lambda can reach it.

For the simplest first deployment, use an RDS instance that is reachable from Lambda and set:

```text
DATABASE_URL=postgresql://USER:PASSWORD@HOST:5432/DBNAME
```

The backend creates the `vector` extension and the required `repos`, `files`, and `chunks` tables on startup/use.

For a private RDS database, deploy the Lambda into subnets that can reach RDS:

```powershell
.\scripts\deploy-backend.ps1 `
  -DatabaseUrl "postgresql://USER:PASSWORD@HOST:5432/DBNAME" `
  -LambdaSubnetIds "subnet-abc,subnet-def" `
  -LambdaSecurityGroupIds "sg-abc"
```

If Lambda is in private subnets and needs to clone GitHub repos or call OpenAI, those subnets need outbound internet access through NAT or another egress path.

## 2. Deploy Backend And Hosting Infra

From the repo root:

```powershell
.\scripts\deploy-backend.ps1 `
  -StackName codebase-assistant-serverless `
  -Region us-east-1 `
  -DatabaseUrl "postgresql://USER:PASSWORD@HOST:5432/DBNAME" `
  -OpenAiApiKey "sk-..." `
  -AllowedOrigins "http://localhost:3000"
```

After deploy, copy these stack outputs:

- `ApiUrl`
- `FrontendBucket`
- `CloudFrontDistributionId`
- `CloudFrontUrl`

## 3. Deploy Frontend

Use the stack outputs:

```powershell
.\scripts\deploy-frontend.ps1 `
  -BucketName "FRONTEND_BUCKET_OUTPUT" `
  -DistributionId "CLOUDFRONT_DISTRIBUTION_ID_OUTPUT" `
  -ApiBaseUrl "API_URL_OUTPUT"
```

## 4. Update CORS

Redeploy the backend with the CloudFront URL as an allowed origin:

```powershell
.\scripts\deploy-backend.ps1 `
  -StackName codebase-assistant-serverless `
  -Region us-east-1 `
  -DatabaseUrl "postgresql://USER:PASSWORD@HOST:5432/DBNAME" `
  -OpenAiApiKey "sk-..." `
  -AllowedOrigins "https://YOUR_CLOUDFRONT_DOMAIN"
```

Then redeploy the frontend if the API URL changed.

## Notes

- Lambda uses `/tmp/codeassist` for temporary repo clones.
- `POST /repos/index` creates an indexing job and sends it to SQS.
- The indexer Lambda processes jobs from SQS and updates `/repos/jobs/{job_id}` progress.
- The frontend polls `/repos/jobs/{job_id}` and enables chat when the job reaches `indexed`.
- Failed SQS messages are retried and then moved to the dead-letter queue.
- Local Llama/Ollama is not part of this serverless deployment. Use OpenAI or move local models to a separate GPU service.
- For production, put Lambda and RDS in a VPC with private subnets and controlled egress.
