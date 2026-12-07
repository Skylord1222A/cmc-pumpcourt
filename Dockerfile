FROM python:3.12-slim

# Hugging Face Spaces runs Docker containers with UID 1000
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PORT=7860
WORKDIR /home/user/app
COPY --chown=user . .

EXPOSE 7860

CMD ["python", "app.py"]
