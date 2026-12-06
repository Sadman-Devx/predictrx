from .models import User

# Self-service registration: the clinical roles and `family` (roadmap #11). `family` is open to the public only because
# of the #12 guards: a family account cannot sign in (password or social) with an unverified email, and it sees a
# patient only through an active FamilyLink + family_view consent. Family accounts can still be created by invite.
# `admin` only via createsuperuser.
REGISTERABLE_ROLES = ("doctor", "pharmacist", "family")
LANGUAGES = ("bn", "en")


def register_user(*, email: str, password: str, display_name: str = "", role: str = "doctor",
                  preferred_language: str = "bn") -> User:
    """Create an account for a self-registering role. The role is validated by the serializer against REGISTERABLE_ROLES."""
    if role not in REGISTERABLE_ROLES:  # defence in depth: never create admin (or any unknown role) from this path
        raise ValueError(f"Role '{role}' cannot self-register")
    return User.objects.create_user(
        email=email,
        password=password,
        role=role,
        display_name=display_name,
        preferred_language=preferred_language,
    )