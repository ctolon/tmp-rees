"""Sahte OpenAI + Anthropic upstream: her yanıta benzersiz id verir, stream destekler."""
import json
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def sse(event, obj):
    head = f"event: {event}\n" if event else ""
    return (head + "data: " + (obj if isinstance(obj, str) else json.dumps(obj)) + "\n\n").encode()


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _json(self, obj):
        b = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _stream(self, chunks):
        b = b"".join(chunks)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):  # Langfuse SDK'nın olası sağlık/proje sorguları
        self._json({})

    def _langfuse_otel(self, raw):
        """Langfuse SDK v4 trace'leri OTLP/protobuf ile yollar; her span'i tek satır olarak kaydet."""
        import gzip
        import re
        from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest

        if self.headers.get("Content-Encoding") == "gzip":
            raw = gzip.decompress(raw)
        req = ExportTraceServiceRequest()
        req.ParseFromString(raw)
        for rs in req.resource_spans:
            for ss in rs.scope_spans:
                for span in ss.spans:
                    attrs = {a.key: a.value.string_value for a in span.attributes}
                    blob = json.dumps(attrs)
                    print("LANGFUSE " + json.dumps({
                        "trace_id": span.trace_id.hex(),
                        "span": span.name,
                        "session": next((v for k, v in attrs.items() if k.endswith("session.id")), None),
                        "labels": sorted(set(re.findall(r"lf[a-z]+-[a-z]+", blob))),
                    }), flush=True)
        self.send_response(200)
        self.send_header("Content-Type", "application/x-protobuf")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if "/otel/" in self.path:
            return self._langfuse_otel(raw)
        body = json.loads(raw or b"{}")
        if self.headers.get("x-test-label"):  # istemci doğrudan bağlandıysa ne gönderdiğini kaydet
            watch = ("session", "affinity", "request-id", "conversation", "thread")
            print("CAPTURE " + json.dumps({
                "label": self.headers["x-test-label"],
                "headers": {k.lower(): v for k, v in self.headers.items()
                            if any(w in k.lower() for w in watch)},
                "prompt_cache_key": body.get("prompt_cache_key"),
            }), flush=True)
        model = body.get("model", "m")
        stream = bool(body.get("stream"))
        u = uuid.uuid4().hex
        path = self.path.split("?")[0]
        if path.endswith("/embeddings"):
            return self._json({"object": "list", "model": model,
                               "data": [{"object": "embedding", "index": 0, "embedding": [0.1, 0.2]}],
                               "usage": {"prompt_tokens": 1, "total_tokens": 1}})
        if path.endswith("/chat/completions"):
            rid = "chatcmpl-" + u
            usage = {"prompt_tokens": 3, "completion_tokens": 1, "total_tokens": 4}
            if stream:
                base = {"id": rid, "object": "chat.completion.chunk", "created": int(time.time()), "model": model}
                return self._stream([
                    sse(None, {**base, "choices": [{"index": 0, "delta": {"role": "assistant", "content": "ok"}, "finish_reason": None}]}),
                    sse(None, {**base, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}], "usage": usage}),
                    sse(None, "[DONE]"),
                ])
            return self._json({"id": rid, "object": "chat.completion", "created": int(time.time()), "model": model,
                               "choices": [{"index": 0, "message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}],
                               "usage": usage})
        if path.endswith("/messages"):
            rid = "msg_" + u
            msg = {"id": rid, "type": "message", "role": "assistant", "model": model, "content": [],
                   "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 3, "output_tokens": 1}}
            if stream:
                return self._stream([
                    sse("message_start", {"type": "message_start", "message": msg}),
                    sse("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}),
                    sse("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "ok"}}),
                    sse("content_block_stop", {"type": "content_block_stop", "index": 0}),
                    sse("message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None}, "usage": {"output_tokens": 1}}),
                    sse("message_stop", {"type": "message_stop"}),
                ])
            return self._json({**msg, "content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn"})
        if path.endswith("/responses"):
            rid = "resp_" + u
            item = {"type": "message", "id": "msg_" + u, "status": "completed", "role": "assistant",
                    "content": [{"type": "output_text", "text": "ok", "annotations": []}]}
            resp = {"id": rid, "object": "response", "created_at": int(time.time()), "status": "completed",
                    "model": model, "output": [item], "parallel_tool_calls": True, "tool_choice": "auto", "tools": [],
                    "usage": {"input_tokens": 3, "output_tokens": 1, "total_tokens": 4}}
            if stream:
                return self._stream([
                    sse("response.created", {"type": "response.created", "sequence_number": 0, "response": {**resp, "status": "in_progress", "output": []}}),
                    sse("response.output_text.delta", {"type": "response.output_text.delta", "sequence_number": 1, "item_id": item["id"], "output_index": 0, "content_index": 0, "delta": "ok"}),
                    sse("response.completed", {"type": "response.completed", "sequence_number": 2, "response": resp}),
                ])
            return self._json(resp)
        self.send_response(404)
        self.send_header("Content-Length", "0")
        self.end_headers()


ThreadingHTTPServer(("0.0.0.0", 9000), H).serve_forever()
