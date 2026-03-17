# Deploying PyroCache

Three deployment options from easiest to most configurable.

---

## Option 1: Railway (Easiest — Free Tier)

1. Push to GitHub:
   ```bash
   git init && git add -A && git commit -m "Initial commit"
   gh repo create pyrocache --public --push
   ```

2. Go to [railway.app](https://railway.app), sign in with GitHub.

3. Click **New Project → Deploy from GitHub repo** → select `pyrocache`.

4. Railway auto-detects the `Dockerfile`. Add a second service for the webapp:
   - Service 1 (PyroCache): Uses `Dockerfile`, port `6380`
   - Service 2 (Webapp): Uses `Dockerfile.webapp`, port `8000`

5. Set environment variables in Railway dashboard:
   ```
   PYROCACHE_HOST=pyrocache.railway.internal
   PYROCACHE_PORT=6380
   APIFY_API_TOKEN=your_token    (optional)
   ```

6. Your app is live at `https://your-app.up.railway.app`

---

## Option 2: Docker Compose on a VPS

Works on any Linux server (DigitalOcean, AWS EC2, Linode, etc.)

### Setup

```bash
# SSH into your server
ssh user@your-server-ip

# Install Docker
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER

# Clone and deploy
git clone https://github.com/YOUR_USERNAME/pyrocache.git
cd pyrocache

# Configure
cp .env.example .env
nano .env  # Add your APIFY_API_TOKEN

# Launch
docker-compose up -d
```

### With HTTPS (Caddy reverse proxy)

```bash
# Install Caddy
sudo apt install -y caddy

# Configure /etc/caddy/Caddyfile
echo '
your-domain.com {
    reverse_proxy localhost:8000
}
' | sudo tee /etc/caddy/Caddyfile

sudo systemctl restart caddy
```

Caddy auto-provisions HTTPS via Let's Encrypt.

### Server Sizing

| Users    | Instance        | Cost      |
|----------|-----------------|-----------|
| Demo     | 1 vCPU, 1GB RAM | ~$5/month |
| Light    | 2 vCPU, 2GB RAM | ~$12/month|
| Moderate | 2 vCPU, 4GB RAM | ~$24/month|

---

## Option 3: AWS EC2

### Launch Instance

1. Go to AWS Console → EC2 → Launch Instance
2. Choose **Amazon Linux 2023** or **Ubuntu 22.04**
3. Instance type: `t3.micro` (free tier eligible)
4. Security group: Allow ports **22** (SSH), **8000** (webapp), **6380** (optional, for redis-cli)

### Deploy

```bash
# SSH in
ssh -i your-key.pem ec2-user@your-ip

# Install Docker
sudo yum install -y docker
sudo systemctl start docker
sudo usermod -aG docker ec2-user

# Install Docker Compose
sudo curl -L "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
sudo chmod +x /usr/local/bin/docker-compose

# Clone and run
git clone https://github.com/YOUR_USERNAME/pyrocache.git
cd pyrocache
cp .env.example .env
# Edit .env with your keys
docker-compose up -d
```

Access at `http://your-ec2-ip:8000`

---

## Environment Variables Reference

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `PYROCACHE_HOST` | No | `127.0.0.1` | Cache server bind address |
| `PYROCACHE_PORT` | No | `6380` | Cache server port |
| `PYROCACHE_MAX_KEYS` | No | `10000` | Max keys before LRU eviction |
| `PYROCACHE_PASSWORD` | No | *(none)* | Enable AUTH requirement |
| `APIFY_API_TOKEN` | No | *(none)* | Enables live web scraping |
| `WEBAPP_API_KEY` | No | *(none)* | Protect API endpoints |
| `ANTHROPIC_API_KEY` | No | *(none)* | AI key prefetcher |
| `VERTEX_AI_KEY` | No | *(none)* | AI key prefetcher (alt) |
| `RATE_LIMIT_MAX` | No | `30` | Requests per window |
| `RATE_LIMIT_WINDOW` | No | `60` | Window in seconds |

---

## Health Check

```bash
curl http://localhost:8000/api/health
# {"status":"healthy","pyrocache":"connected","apify":"demo_mode","version":"1.0.0"}
```

## Monitoring

Watch live logs:
```bash
docker-compose logs -f
```

Check cache stats:
```bash
curl http://localhost:8000/api/stats
```
