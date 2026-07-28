from fastapi import FastAPI

app = FastAPI()


@app.get("/")
def home():
    return {
        "message": "Statement2Excel AI Backend Running"
    }