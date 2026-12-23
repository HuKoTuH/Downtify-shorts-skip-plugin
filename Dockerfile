FROM python:3.13-alpine
WORKDIR /app
COPY shorts_skip.py /app/shorts_skip.py
RUN chmod 755 /app/shorts_skip.py
USER 1000:1000
CMD ["python", "/app/shorts_skip.py"]
