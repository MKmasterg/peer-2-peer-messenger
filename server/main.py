from fastapi import FastAPI, HTTPException, status, Query
from pydantic import BaseModel
import redis
import json
from typing import List
import os

app = FastAPI(title="P2P STUN Server")

REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))

try:
    r = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, db=0, decode_responses=True)
    r.ping() # Check connection
except redis.ConnectionError:
    print("Warning: Could not connect to Redis. Ensure it is running.")

class PeerRegister(BaseModel):
    username: str
    ip: str
    port: int

class PeerInfo(BaseModel):
    username: str
    ip: str
    port: int

@app.post("/register", status_code=status.HTTP_201_CREATED)
def register_peer(peer: PeerRegister):
    """
    Register a peer with their username, IP, and port.
    """
    if not r:
        raise HTTPException(status_code=500, detail="Database not available")

    # Check if username already exists
    if r.exists(f"peer:{peer.username}"):
        raise HTTPException(status_code=400, detail="Username already registered")

    # Store peer data
    peer_data = peer.model_dump()
    
    # Store the user mapping
    r.set(f"peer:{peer.username}", json.dumps(peer_data))
    
    # Add to a set of all peers for easy listing
    r.sadd("peers", peer.username)
    
    return {"message": "Registered successfully", "peer": peer_data}

@app.get("/peers", response_model=List[str])
def get_peers():
    """
    Return a list of all currently registered peers (usernames).
    """
    if not r:
        raise HTTPException(status_code=500, detail="Database not available")
        
    peers = r.smembers("peers")
    return list(peers)

@app.get("/peerinfo", response_model=PeerInfo)
def get_peer_info(username: str = Query(..., description="The username to lookup")):
    """
    Return the specific connection details (IP/Port) for a requested username.
    """
    if not r:
        raise HTTPException(status_code=500, detail="Database not available")

    data = r.get(f"peer:{username}")
    if not data:
        raise HTTPException(status_code=404, detail="Peer not found")
    
    return json.loads(data)

@app.get("/")
def read_root():
    return {"status": "P2P STUN Server is running (Phase 1)"}
