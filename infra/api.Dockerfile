FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libgl1 libglib2.0-0 libegl1 libgles2 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY ml ml
COPY api api
RUN pip install --no-cache-dir ./ml "./api[pose]" scikit-learn
COPY docs/evaluation docs/evaluation
ENV PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "shotrecall_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
