FROM node:22-slim AS web
WORKDIR /web
COPY web/package*.json ./
RUN npm install
COPY web/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /srv
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY app/ app/
RUN python -m app.lstm
COPY --from=web /web/dist web/dist
CMD ["uvicorn", "app.serve:app", "--host", "0.0.0.0", "--port", "8000"]
