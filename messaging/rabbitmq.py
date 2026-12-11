import json
import os
import time
import pika

RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/%2F")
EXCHANGE_NAME = "concert_events"

def _connection():
    params = pika.URLParameters(RABBITMQ_URL)
    params.heartbeat = 30
    params.blocked_connection_timeout = 10
    return pika.BlockingConnection(params)

def publish_event(event_type, payload, retries=5):
    last_error = None
    for attempt in range(retries):
        connection = None
        try:
            connection = _connection()
            channel = connection.channel()
            channel.exchange_declare(exchange=EXCHANGE_NAME, exchange_type="topic", durable=True)
            channel.basic_publish(
                exchange=EXCHANGE_NAME,
                routing_key=event_type,
                body=json.dumps(payload, default=str).encode("utf-8"),
                properties=pika.BasicProperties(delivery_mode=2, content_type="application/json"),
                mandatory=True
            )
            return
        except Exception as exc:
            last_error = exc
            time.sleep(min(2 ** attempt, 8))
        finally:
            if connection and connection.is_open:
                connection.close()
    raise RuntimeError(f"Could not publish {event_type}") from last_error

def consume(queue_name, routing_key, callback):
    connection = _connection()
    channel = connection.channel()
    channel.exchange_declare(exchange=EXCHANGE_NAME, exchange_type="topic", durable=True)
    channel.queue_declare(queue=queue_name, durable=True)
    channel.queue_bind(exchange=EXCHANGE_NAME, queue=queue_name, routing_key=routing_key)
    channel.basic_qos(prefetch_count=1)
    channel.basic_consume(queue=queue_name, on_message_callback=callback)
    channel.start_consuming()
