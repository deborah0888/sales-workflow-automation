from typing import Dict, List
from fastapi import WebSocket

# Cap how many historical log lines we retain per workflow to avoid
# unbounded memory growth for very long-running workflows.
MAX_HISTORY_PER_WORKFLOW = 500


class ConnectionManager:
    def __init__(self):
        # Maps workflow_id -> List of active WebSockets
        self.active_connections: Dict[str, List[WebSocket]] = {}
        # Maps workflow_id -> List of log payloads already broadcast.
        # This lets a websocket client that connects slightly after the
        # workflow started (there's an inherent race between the POST
        # response and the client opening the socket) still see every log
        # line, instead of silently missing whatever was emitted first.
        self.log_history: Dict[str, List[dict]] = {}

    async def connect(self, workflow_id: str, websocket: WebSocket):
        await websocket.accept()
        if workflow_id not in self.active_connections:
            self.active_connections[workflow_id] = []
        self.active_connections[workflow_id].append(websocket)

        # Replay anything already broadcast before this client connected.
        for payload in self.log_history.get(workflow_id, []):
            try:
                await websocket.send_json(payload)
            except Exception:
                # Client disconnected mid-replay; the normal disconnect
                # handling in the websocket endpoint will clean it up.
                break

    def disconnect(self, workflow_id: str, websocket: WebSocket):
        if workflow_id in self.active_connections:
            if websocket in self.active_connections[workflow_id]:
                self.active_connections[workflow_id].remove(websocket)
            if not self.active_connections[workflow_id]:
                del self.active_connections[workflow_id]

    async def broadcast_log(self, workflow_id: str, agent_name: str, msg_type: str, message: str):
        """
        Send a log line to all active connections for a given workflow,
        and record it in history so late-connecting clients can catch up.
        """
        payload = {
            "agent": agent_name,
            "type": msg_type,
            "message": message
        }

        history = self.log_history.setdefault(workflow_id, [])
        history.append(payload)
        if len(history) > MAX_HISTORY_PER_WORKFLOW:
            del history[: len(history) - MAX_HISTORY_PER_WORKFLOW]

        if workflow_id not in self.active_connections:
            return

        # Gather disconnected websockets to prune
        to_remove = []
        for connection in self.active_connections[workflow_id]:
            try:
                await connection.send_json(payload)
            except Exception:
                to_remove.append(connection)

        for conn in to_remove:
            self.disconnect(workflow_id, conn)

    def clear_history(self, workflow_id: str):
        """Optional cleanup once a workflow is fully finished and consumed."""
        self.log_history.pop(workflow_id, None)


manager = ConnectionManager()
