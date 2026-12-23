# CrimeLensAI AWS deployment

Use a separate AWS staging environment to validate the local Compose release before admitting official FIRs. All service images can be built from the existing Dockerfiles. Publish immutable image tags or digests to ECR.

| Image | Build context and Dockerfile | Runtime |
|---|---|---|
| Web | `frontend/` and `frontend/Dockerfile` | ECS Fargate, port 8080, health `/healthz` |
| API | `services/case-api/` and its Dockerfile | ECS Fargate, port 8000, health `/health`; Tesseract and all three OCR models are included |
| Extraction | `services/entity-extraction-service/` and its Dockerfile | Private ECS service, port 8001 |
| Graph | `services/graph-service/` and its Dockerfile | Private ECS service, port 8002 |
| Ledger | `services/audit-ledger-service/` and its Dockerfile | Private ECS service, port 8003 |
| Ingestion | `services/ingestion-service/` and its Dockerfile | Private ECS service, port 8004 |
| Migrate | Repository root, `database/Dockerfile` | One-off ECS task with a database migration credential |

1. Put the public ALB in public subnets. Attach an ACM certificate and redirect HTTP to HTTPS. Route `/api/v1/*` to the API target group and all other application paths to the web target group. Enable TLS for the browser-facing connection. Docker web builds default to same-origin API requests. Set `VITE_ENABLE_DEMO_ACCOUNTS=false` and configure the API with `ALLOWED_ORIGINS=[]`. For distinct web and API origins, set the Docker build arguments `VITE_USE_SAME_ORIGIN=false` and `VITE_API_BASE_URL` to the API origin, then allow only the deployed frontend HTTPS origin on the API.
2. Run ECS tasks in private subnets with no public IPs. Permit ALB ingress only to the web and API task ports. Use private service discovery for the four internal APIs. Grant ingress on their ports only to callers that require it. Allow the ingestion service to call back to the API's private endpoint. Route ECR, logging, secret access and any required Neo4j egress using the approved network design.
3. Use a private RDS PostgreSQL 16 instance with encryption, automated backups, and TLS verification. Install or mount the current RDS CA bundle in the migration, API and ledger tasks. Set `sslmode=verify-full` and the container path for `sslrootcert` on each database URL. Keep the database owner URL in the migration task alone. Confirm the owner can create and manage the two restricted application roles. Run and verify the migration task before starting or rolling the API and ledger.
4. Use a persistent EFS access point mounted at `/data/uploads` on every API task. Configure POSIX UID/GID 10001, access point authorization and transit encryption. Restrict NFS ingress to the API security group. Verify that a file created by one task is readable after replacement. Back up the upload filesystem independently of RDS.
5. Configure a real Neo4j database with an approved private network path or a TLS-protected managed Neo4j endpoint. Set `GRAPH_BACKEND=neo4j` and supply its URI and credentials to the graph service. Confirm connectivity from the graph task and verify case membership after a test FIR.
6. Start the private services, then the API and web. Send container logs to CloudWatch with restricted access and a defined retention policy. Record service health without logging uploaded documents, OCR text, credentials, or authorization headers. Use a connection idle timeout that permits FIR processing and test it with scans near the service limit.

| Task | Variables to configure |
|---|---|
| Migrate | `MIGRATION_DATABASE_URL`, `API_DATABASE_PASSWORD`, `LEDGER_DATABASE_PASSWORD`, `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD`, `SEED_SYNTHETIC=false`, `ALLOW_DEMO_SEED=false` |
| API | `ENVIRONMENT=production`, `DEBUG=false`, `DATA_BACKEND=postgres`, `DATABASE_URL` (API role), `SECRET_KEY`, `SERVICE_AUTH_TOKEN`, `ALLOWED_ORIGINS`, `UPLOAD_DIR=/data/uploads`, `AI_SERVICE_URL`, `GRAPH_SERVICE_URL`, `LEDGER_SERVICE_URL`, `INGESTION_SERVICE_URL` |
| Extraction | `ENVIRONMENT=production`, `SERVICE_AUTH_TOKEN` |
| Graph | `ENVIRONMENT=production`, `GRAPH_BACKEND=neo4j`, `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`, `SERVICE_AUTH_TOKEN` |
| Ledger | `ENVIRONMENT=production`, `LEDGER_DATABASE_URL` (ledger role), `LEDGER_AUTO_MIGRATE=false`, `SERVICE_AUTH_TOKEN` |
| Ingestion | `ENVIRONMENT=production`, `API_SERVICE_URL`, `SERVICE_AUTH_TOKEN` |

Use Secrets Manager references in ECS task definitions for credentials and signing and service tokens. Restrict task execution roles to their specific secret ARNs. Rotate the bootstrap password after provisioning and control who can rerun the bootstrap task.

## Evidence archive and release gates

The application checks uploaded bytes against an immutable database digest and records the check in the audit outbox. Original bytes reside on EFS. The optional [CloudFormation archive](evidence-archive.yaml) provisions a separate private, versioned bucket with Object Lock enabled. It does not alter FIR ingestion or automatically archive objects. An authorized archive process should upload the originals and independent ledger checkpoints, retain their S3 version IDs and checksums, and apply per-version retention based on the approved records policy. Validate retention and restoration with disposable staging objects before enabling the archive for official records.

- Run repository CI and the isolated Compose workflows. Review the same checks in AWS staging using authorized fixtures.
- Verify database migration 004, runtime role permissions, application health, EFS persistence, and Neo4j writes.
- Through the staging browser, sign in, preview and process digital and scanned FIRs, inspect page references, review related cases and alerts, and check report export and its checksum.
- Verify unauthorized and cross-case access restrictions, CORS, and file integrity checks. Confirm backups and recovery before accepting official records.
- Measure OCR and extraction quality on authorized, sanitized official documents before making accuracy claims. See [FIR evaluation](../../docs/development/fir-evaluation.md).

References: [ECS and EFS](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/efs-volumes.html), [Fargate task definition](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task_definition_parameters.html), [S3 Object Lock](https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock-configure.html).

## Proposed AWS architecture

```mermaid
flowchart LR
    browser["Officer browser"] -->|"HTTPS · ACM certificate"| alb
    subgraph vpc["AWS VPC"]
        subgraph public["Public subnets"]
            alb["Application Load Balancer"]
        end
        subgraph private["Private subnets"]
            subgraph ecs["ECS Fargate"]
                web["Web frontend"]
                api["Case API · Tesseract OCR"]
                extraction["Entity extraction"]
                graph["Graph service"]
                ledger["Audit ledger"]
                ingestion["Ingestion"]
                migrate["One-off migration task"]
            end
            db[("RDS PostgreSQL 16")]
            efs[("EFS evidence uploads")]
        end
        alb -->|"/api/v1/*"| api
        alb -->|"Application routes"| web
        api --> extraction
        api --> graph
        api --> ledger
        api --> ingestion
        ingestion --> api
        api --> db
        ledger --> db
        migrate --> db
        api --> efs
    end
    graph -->|"TLS"| neo4j[("Managed Neo4j")]
    ecr["Amazon ECR"] -->|"Container images"| ecs
    secrets["AWS Secrets Manager"] -->|"Task secrets"| ecs
    ecs -->|"Container logs"| logs["Amazon CloudWatch"]
    efs -.->|"Separate archive process"| s3[("Optional S3 Object Lock archive")]
```

This is the proposed staging topology described above. The CloudFormation
template in this directory covers the optional archive bucket.
