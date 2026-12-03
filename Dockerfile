FROM python:3.12-slim
WORKDIR /app
COPY app.py index.html upgrade.js map.js sw.js manifest.json icon.svg ./
ENV ANI_HOST=0.0.0.0 ANI_DB=/data/ani.db ANI_HTTPS=1 PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["python", "app.py"]
