# push: the stand-in for the phone push provider. Standard library only: nothing to install.
FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY push.py .
EXPOSE 8090
CMD ["python", "push.py"]
