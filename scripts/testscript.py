import requests

resp = requests.get(
    "http://api.phaeton.kz/api/Search",
    params={
        "Article":  "SD4001",
        "UserGuid": "f49c7cce-e630-11ec-bba7-f8f21e092c7d",
        "ApiKey":   "bqfYMfZbcOQvSkjGNJSc",
    },
    timeout=10
)
print(resp.json())