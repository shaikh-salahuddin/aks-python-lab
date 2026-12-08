# Dynamic Python Cloud & AKS Lab

A reusable, GitHub-ready **Dynamic Python Web + Microservices** repository built so you never have to write throwaway custom Apache/Nginx containers again when testing **AKS (Azure Kubernetes Service)**, **Azure App Service**, **Docker Compose**, or **Container Registries**.

---

## Architecture Overview

```text
Internet / Browser
       │
       ├──► [LoadBalancer: web-lb] ──────────► [web-app Pods (x3)]  (Dockerfile.web)
       │                                              │
       └──► [LoadBalancer: nginx-gateway-lb] ─► [nginx Pods (x2)]   (Dockerfile.nginx)
                                                      │
                     ┌────────────────────────────────┴───────────────────────────────┐
                     ▼                                                                ▼
         [ClusterIP: web-service]                                        [ClusterIP: api-service]
                     │                                                                ▲
                     └─────────────── calls http://api-service:5000 ──────────────────┤
                                                                                      │
                                                           [worker-app Pods (x2)] ────┘
                                                           (heartbeats via CoreDNS)
```

- **Standalone friendly**: If `BACKEND_API_URL` is not set (for example on **Azure App Service** or a single container), the Web Dashboard runs cleanly in standalone mode.
- **Multi-Pod AKS friendly**: When deployed to **AKS**, it automatically reads Downward API variables (`POD_NAME`, `POD_IP`, `NODE_NAME`, `POD_NAMESPACE`), color-codes each Pod, visualizes `ClusterIP` & `LoadBalancer` round-robin routing, and lets you test Liveness/Readiness probes and HPA autoscaling from the browser!

---

## Dockerfiles Included (Root + 5 Specialized Pod Images)

| File | Role / Purpose | AKS / Cloud Concept Taught |
|---|---|---|
| [`Dockerfile`](./Dockerfile) | Universal Python Web App (`PORT` / `WEBSITES_PORT` aware) | Single-container deploy for **Azure App Service**, ACR, or quick `docker build .` |
| [`dockerfiles/Dockerfile.web`](./dockerfiles/Dockerfile.web) | Web Dashboard Pod + `curl`, `dnsutils`, `ping`, `nc` | Frontend `Deployment`, `LoadBalancer`, Downward API, and `kubectl exec` network debugging |
| [`dockerfiles/Dockerfile.api`](./dockerfiles/Dockerfile.api) | Backend REST API Pod (`PORT=5000`, `APP_ROLE=api`) | Internal `ClusterIP` Service discovery (`http://api-service:5000`) & round-robin balancing |
| [`dockerfiles/Dockerfile.worker`](./dockerfiles/Dockerfile.worker) | Headless Background Worker Pod (no HTTP port) | Non-HTTP Pods, `SIGTERM` graceful shutdown, `kubectl logs`, and `exec` liveness probes |
| [`dockerfiles/Dockerfile.prod`](./dockerfiles/Dockerfile.prod) | Multi-stage Alpine Non-Root Hardened Image (`UID 10001`) | Multi-stage builds, minimal image size, and Pod `securityContext` (`runAsNonRoot: true`) |
| [`dockerfiles/Dockerfile.nginx`](./dockerfiles/Dockerfile.nginx) | Nginx Reverse Proxy Gateway (`nginx/default.conf.template`) | L7 routing (`/` -> `web-service`, `/backend/` -> `api-service`) & proxy headers |

---

## 1. Run Locally (Python or Docker Compose)

### Option A: Pure Python (standalone)
```bash
pip install -r requirements.txt
python app.py
# Open http://localhost:8000
```

### Option B: All 5 Pods Locally with Docker Compose
```bash
docker compose up --build
```
- **Web Dashboard**: http://localhost:8000
- **Hardened Prod Web**: http://localhost:8001
- **Backend API**: http://localhost:5000/api/telemetry
- **Nginx Gateway**: http://localhost:8080 (and http://localhost:8080/backend/api/telemetry)

---

## 2. Deploy to Azure App Service (From GitHub)

### Option A: Direct Python Code Deployment (No Docker needed)
1. Push this repo to GitHub.
2. Create a **Linux Python 3.12** Azure Web App connected to your GitHub repo.
3. App Service detects `requirements.txt` and `app.py`/`wsgi.py` automatically.
   - Optional Startup Command: `gunicorn --bind=0.0.0.0 --timeout 600 wsgi:app`
4. Optional App Settings:
   - `APP_ENV=azure-app-service`
   - `APP_THEME=emerald` (choices: `ocean`, `emerald`, `sunset`, `midnight`)
   - `APP_MESSAGE=Running on Azure App Service!`

### Option B: Custom Container Deployment
1. Build the root `Dockerfile` and push to ACR or Docker Hub.
2. Point App Service to that image; it automatically binds to Azure's `PORT` / `WEBSITES_PORT`.

---

## 3. Build Images in Azure Container Registry (ACR) & Deploy to AKS

### Step 1: Build all 5 Pod images directly in ACR (no local Docker daemon needed!)
```bash
ACR_NAME="<YOUR_ACR>"

az acr build -r $ACR_NAME -t aks-python-web:v1  -f dockerfiles/Dockerfile.web .
az acr build -r $ACR_NAME -t aks-python-api:v1  -f dockerfiles/Dockerfile.api .
az acr build -r $ACR_NAME -t aks-python-worker:v1 -f dockerfiles/Dockerfile.worker .
az acr build -r $ACR_NAME -t aks-python-prod:v1 -f dockerfiles/Dockerfile.prod .
az acr build -r $ACR_NAME -t aks-python-nginx:v1 -f dockerfiles/Dockerfile.nginx .
```

### Step 2: Update the registry name in `k8s/*.yaml` and apply
Replace `<YOUR_ACR>` in `k8s/*.yaml` with your ACR name, then:
```bash
kubectl apply -f k8s/00-namespace.yaml
kubectl apply -f k8s/
kubectl get all -n aks-python-lab
```

Wait for `web-lb` and `nginx-gateway-lb` to get an `EXTERNAL-IP`:
```bash
kubectl get svc -n aks-python-lab -w
```

---

## 4. Hands-On AKS Learning Experiments

1. **Watch LoadBalancer & ClusterIP Round-Robin**:
   - Open the `web-lb` external IP in your browser and click **Refresh (Test LB)** — watch the **Pod Chip** name & color change across the 3 `web-app` pods.
   - Click **Ping Backend API (x5)** — watch `web-app` call `http://api-service:5000` and observe different `api-app` pods responding!
2. **Readiness vs. Liveness Probes**:
   - Click **Toggle Readiness** in the UI (or curl `/api/probe/toggle`). Run `kubectl get endpoints web-service -n aks-python-lab` — that Pod IP disappears from Service endpoints without restarting!
   - Click **Toggle Liveness** — watch `RESTARTS` increment in `kubectl get pods -n aks-python-lab -w`.
3. **CoreDNS & Pod-to-Pod Networking**:
   ```bash
   kubectl exec -it deploy/web-app -n aks-python-lab -- nslookup api-service
   kubectl exec -it deploy/web-app -n aks-python-lab -- curl -s http://api-service:5000/api/telemetry
   ```
4. **Horizontal Pod Autoscaler (HPA)**:
   - Run `kubectl get hpa -n aks-python-lab -w`
   - Click **CPU Stress (5s for HPA)** a few times (or hit `/api/stress`) and watch AKS scale `web-app` from 2 up to 6 pods!
5. **ConfigMap Theme Change**:
   - Edit `APP_THEME` in `k8s/01-configmap-secret.yaml` from `ocean` to `sunset`, apply it, and run:
     `kubectl rollout restart deployment/web-app -n aks-python-lab`
