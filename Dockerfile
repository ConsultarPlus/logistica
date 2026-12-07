FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DJANGO_SETTINGS_MODULE=config.settings
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# La clave solo existe durante este paso: collectstatic no usa la base ni secretos reales.
RUN DJANGO_SECRET_KEY=collectstatic python manage.py collectstatic --noinput \
    && useradd --system --no-create-home app
USER app
EXPOSE 8000
CMD ["sh", "/app/entrypoint.sh"]
