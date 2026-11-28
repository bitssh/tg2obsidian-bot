from tg2obsidian_bot.tokens import hash_token, new_token


def test_tokens_are_random_and_hashes_stable():
    assert new_token() != new_token()
    assert len(new_token()) >= 40
    assert hash_token("abc") == hash_token("abc") != hash_token("abd")
