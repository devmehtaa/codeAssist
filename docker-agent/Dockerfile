FROM python:3.12-slim

WORKDIR /agent

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY aiops_agent ./aiops_agent

CMD ["python", "-m", "aiops_agent.main"]
