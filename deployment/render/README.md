# Render and Vercel free demo

The existing Vercel Hobby production domain is [crime-lens-ai-two.vercel.app](https://crime-lens-ai-two.vercel.app). The Render Blueprint provisions five Free web services and one Free PostgreSQL 16 database in Singapore. All inter-service HTTP requests use the target service's public HTTPS URL. PostgreSQL uses the Render internal connection string. The Blueprint generates the shared service token, signing key and database role passwords.

## Neo4j Aura dashboard

1. In the [Aura Console](https://console.neo4j.io/), create a blank **AuraDB Free** instance, or use an existing Free instance dedicated to these synthetic cases.
2. Save the generated password privately. Copy the encrypted connection URI and username from the connection details. An AuraDB Free instance can pause after inactivity. Resume it from the console if the graph health check fails while the instance is paused.

## Render dashboard

1. [Create a Blueprint from this repository](https://dashboard.render.com/blueprint/new?repo=https://github.com/bharath0757/CrimeLensAI) after the intended commit passes CI. Install or grant the Render GitHub integration access if prompted.
2. Review the plan and confirm that each of the five services and the database shows **Free**. An older Blueprint using private services may require a fresh Blueprint because the service type changes. Review any proposed replacement before applying it.
3. Enter these values from Aura in the graph service. On an existing Blueprint, open the graph service's **Environment** page to enter them.

   | Key | Value |
   | --- | --- |
   | `NEO4J_URI` | The full Aura URI beginning with `neo4j+s://` |
   | `NEO4J_USER` | The Aura username, usually `neo4j` |
   | `NEO4J_PASSWORD` | The Aura database password |

4. Check the other values Render fills from the Blueprint. The Case API's `ALLOWED_ORIGINS` is `["https://crime-lens-ai-two.vercel.app"]`. Keep `MIGRATION_DATABASE_URL` pointed at the internal database owner connection that Render supplies. The API bootstraps the runtime roles and schema on startup. The migration user needs `CREATEROLE` and must own the application schema objects. The API and ledger connect with their restricted roles. Keep the public demo settings `PUBLIC_DEMO=true`, `ALLOW_DEMO_SEED=true` and `SEED_SYNTHETIC=false`. Startup seeds only the two non-admin accounts. Load cases through the API or frontend.
5. If any service URL is missing after sync, copy the corresponding service's full HTTPS URL from Render into the environment variable below.

   | Service | Keys and destinations |
   | --- | --- |
   | Case API | `AI_SERVICE_URL` → extraction, `GRAPH_SERVICE_URL` → graph, `LEDGER_SERVICE_URL` → ledger, `INGESTION_SERVICE_URL` → ingestion |
   | Graph | `EXTRACTION_SERVICE_URL` → extraction |
   | Ingestion | `API_SERVICE_URL` → Case API |

6. Check each service's `/health`. Expect the Case API logs to report `Schema migrations and deployment bootstrap completed successfully` and the graph health response to report `neo4j: connected`. Verify that each internal service returns HTTP 401 on `/docs` without an `X-Service-Token` header.

Free Render web services sleep after idle time, and Free Postgres expires after 30 days. Public-demo uploads and case records are stored in PostgreSQL so they can survive web-service restarts. Use a Render workspace without a payment method if you need services to suspend at the free usage limits. [Render Free limits](https://render.com/docs/free)

## Vercel dashboard

In **crime-lens-ai → Settings → Environment Variables**, add these Production variables and redeploy. Both supported root directories use Node.js 24 and their respective `vercel.json` files.

| Key | Value |
| --- | --- |
| `VITE_API_BASE_URL` | Copy the verified public Case API HTTPS origin from Render, with no path. The repository fallback uses `https://crimelens-api-xdye.onrender.com`. If Render assigns a different hostname, replace the fallback and rewrites with the assigned value. |
| `VITE_ENABLE_DEMO_ACCOUNTS` | Leave unset. The public demo shows the Investigator sign-in details when the demo domain uses its designated Render API. |

## Load and verify the synthetic demo

From the repository root, with the Case API's Python dependencies installed, run:

```bash
python scripts/load_demo_firs.py --api-url https://<case-api-host> --report /tmp/crimelens-demo-report.pdf
```

This signs in as the demo investigator, uploads the five presentation FIRs, checks OCR on a raster PDF, verifies a linked case and downloads a report with a matching SHA-256 digest. Run it against the synthetic demo database. Use the investigator login from the README to verify Case Intake, Case Linkage, Network Analysis, and Evidence Report in the production browser.
