import pytest

from src.core.identity_policy import email_problem, name_problem


@pytest.mark.parametrize("email", [
    "paymnl.test1@gmail.com", "test@gmail.com", "johntest123@x.com".replace("johntest", "testjohn"),
    "fake.user@yahoo.com", "someone@mailinator.com", "x@sub.yopmail.com", "a@example.com",
    "real.name@golf.test", "asdf@gmail.com", "qwerty1@gmail.com", "noreply@club.ng", "aaaa@gmail.com",
    "bad@@gmail.com", "no-at-sign.com", "a..b@gmail.com",
])
def test_refused_emails(email):
    assert email_problem(email)


@pytest.mark.parametrize("email", [
    "peteradeshina3@gmail.com", "peteradeshina3+1@gmail.com", "taofeek.abimbola@aiq.ng",
    "olobayokunle23@gmail.com", "08012345678@yahoo.com", "x7h2k@privaterelay.appleid.com",
    "ade.o'brien@mail.com", "celestine.okafor@outlook.com", "testimony.okon@gmail.com",
])
def test_real_emails_pass(email):
    assert email_problem(email) is None


@pytest.mark.parametrize("first,last", [
    ("Done", "Test"), ("Test", "User"), ("John", "Doe1"), ("Fake", "Name"), ("Asdf", "Ghjk"),
    ("A", "Okafor"), ("Demo", "Player"), ("aaaa", "Bello"), ("John", "<script>"), ("Null", "Null"),
])
def test_refused_names(first, last):
    assert name_problem(first, last)


@pytest.mark.parametrize("first,last", [
    ("Adekunle", "Ariyibi"), ("Ifeanyi", "Ndubuisi"), ("Ogah-Ede", "Blessing"), ("Mary-Ann", "O'Brien"),
    ("Chukwuemeka", "Okonkwo-Adeyemi"), ("José", "Núñez"), ("St. John", "Smith"), ("Abdulbaaqi", "Abdulbaki"), ("Testimony", "Okon"), ("Agada", "Elachi, SAN"),
])
def test_real_names_pass(first, last):
    assert name_problem(first, last) is None
