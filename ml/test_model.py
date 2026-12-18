from predict import predict_wait


def test_wait_model_predicts_nonnegative_minutes():
    result = predict_wait(
        hour=13,
        weekday=0,
        queue_length=12,
        counters=2,
        priority_share=0.2,
        recent_service_time=7.0,
    )
    assert isinstance(result, int)
    assert result >= 0
