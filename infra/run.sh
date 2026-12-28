#!/usr/bin/env bash
# Starts the backend in the Lambda function. 8080 is the default port of the Lambda Web Adapter.
exec python -u -m uvicorn ask_my_blog.backend:app --port 8080 --no-access-log
