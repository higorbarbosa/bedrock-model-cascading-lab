# ParcelMind runtime

Run from the repository root in **AWS CloudShell, us-east-1**. Use synthetic data. See the [English guide](../README.md) or [guia em português](../README.pt-BR.md) for required permissions and the measurement protocol.

```bash
python3 lab.py deploy
python3 lab.py resources
python3 lab.py check
python3 lab.py run
python3 lab.py records
python3 lab.py report
python3 lab.py cleanup
```

[stack.py](stack.py) synthesizes CloudFormation with the source of [worker.py](worker.py) inline. [lab.py](../lab.py) uses the active Boto3 credentials. Keep run.json private and in place until cleanup. The worker only receives a ticket and mode. The client owns reference labels, elapsed time and cost math. The table excludes text and quotes. The sample pricing constants in lab.py and replay.py are USD per million tokens. Update both before reusing the estimates.

Flow for the cascade, with direct calls to either model as separate baselines:

```mermaid
flowchart LR
  C[Signed client] --> G[HTTP API] --> L[Lambda]
  A[AppConfig] --> L
  L --> M[Nova Micro]
  M --> D{Score below threshold?}
  D -->|Yes| P[Nova Pro]
  D -->|No| R[Result]
  P --> R
  R --> T[DynamoDB]
  R --> W[CloudWatch]
```
