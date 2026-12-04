FROM python:3.12-slim
WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py db_schema.py index.html upgrade.js map.js weather.js sw.js manifest.json icon.svg ./

ENV ANI_HOST=0.0.0.0 ANI_HTTPS=1 PYTHONUNBUFFERED=1

EXPOSE 8000
CMD ["python", "app.py"]