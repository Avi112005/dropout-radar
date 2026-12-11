FROM python:3.12-slim
ARG TOOLBOX_VERSION=1.19.0
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TOOLBOX_URL=http://127.0.0.1:5000 PORT=8080
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
 && curl -fsSL -o /usr/local/bin/toolbox \
    "https://storage.googleapis.com/mcp-toolbox-for-databases/v${TOOLBOX_VERSION}/linux/amd64/toolbox" \
 && chmod +x /usr/local/bin/toolbox && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY dropout_radar_agent ./dropout_radar_agent
COPY toolbox/tools.template.yaml toolbox/render_tools_yaml.py ./toolbox/
COPY .dataplex ./.dataplex
COPY .streamlit ./.streamlit
COPY entrypoint.sh .
RUN chmod +x entrypoint.sh
EXPOSE 8080
ENTRYPOINT ["/app/entrypoint.sh"]
