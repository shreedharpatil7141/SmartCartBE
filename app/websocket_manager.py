from typing import Dict, Set
from fastapi import WebSocket
import json
import asyncio

class WSManager:
    def __init__(self):
        self.cart_rooms: Dict[str, Set[WebSocket]] = {}

    async def connect(self, cart_id: str, ws: WebSocket):
        await ws.accept()
        self.cart_rooms.setdefault(cart_id, set()).add(ws)

    def disconnect(self, cart_id: str, ws: WebSocket):
        if cart_id in self.cart_rooms and ws in self.cart_rooms[cart_id]:
            self.cart_rooms[cart_id].remove(ws)
            if not self.cart_rooms[cart_id]:
                del self.cart_rooms[cart_id]

    async def broadcast_cart(self, cart_id: str, payload: dict):
        if cart_id not in self.cart_rooms:
            return
        dead = []
        msg = json.dumps(payload, default=str)
        for ws in list(self.cart_rooms[cart_id]):
            try:
                await ws.send_text(msg)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(cart_id, ws)

ws_manager = WSManager()
