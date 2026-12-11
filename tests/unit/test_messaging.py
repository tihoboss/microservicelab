from messaging.rabbitmq import EXCHANGE_NAME

def test_rabbitmq_exchange_name_is_stable():
    assert EXCHANGE_NAME == "concert_events"
