"""AWS Lambda entrypoint wrapping the FastAPI app with Mangum."""

from mangum import Mangum

from .main import app

handler = Mangum(app, lifespan="off")
