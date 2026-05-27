import random

from app.models import Role

# Human-friendly metadata for each role (used in prompts and UI).
ROLE_INFO: dict[Role, dict] = {
    Role.TOWNSFOLK: {
        "label": "Townsfolk",
        "team": "village",
        "blurb": "You have no special power. Find the Shadows by reasoning and voting.",
        "has_night_action": False,
    },
    Role.SHADOW_WALKER: {
        "label": "Shadow Walker",
        "team": "shadows",
        "blurb": "Each night you and your fellow Shadows secretly choose a victim to eliminate.",
        "has_night_action": True,
    },
    Role.ORACLE: {
        "label": "Oracle",
        "team": "village",
        "blurb": "Each night you may inspect one player to learn if they are Village or Shadow.",
        "has_night_action": True,
    },
    Role.GUARDIAN: {
        "label": "Guardian",
        "team": "village",
        "blurb": "Each night you may protect one player from being eliminated.",
        "has_night_action": True,
    },
    Role.MARKSMAN: {
        "label": "Marksman",
        "team": "village",
        "blurb": "If you are eliminated you immediately take one other player down with you.",
        "has_night_action": False,
    },
    Role.ALCHEMIST: {
        "label": "Alchemist",
        "team": "village",
        "blurb": "You hold one heal potion and one poison, each usable once on any night.",
        "has_night_action": True,
    },
    Role.FOOL: {
        "label": "Fool",
        "team": "neutral",
        "blurb": "You win instantly and alone if the village votes you out during the day.",
        "has_night_action": False,
    },
    Role.ACOLYTE: {
        "label": "Acolyte",
        "team": "shadows",
        "blurb": "You know the Shadows and win with them, but you have no night kill and read as Village.",
        "has_night_action": False,
    },
}


def assign_roles(num_players: int, rng: random.Random | None = None) -> list[Role]:
    """Auto-balance roles for a given player count.

    Roughly one Shadow Walker per four players, the Oracle added first among
    specials, then Guardian, then the remaining specials as the count grows.
    Everyone left over is Townsfolk.
    """
    rng = rng or random.Random()
    if num_players < 3:
        raise ValueError("Need at least 3 players")

    num_shadows = max(1, num_players // 4)
    roles: list[Role] = [Role.SHADOW_WALKER] * num_shadows

    # Special village/neutral roles, layered in by player count, in priority order.
    special_ladder = [
        (Role.ORACLE, 3),
        (Role.GUARDIAN, 5),
        (Role.MARKSMAN, 6),
        (Role.ALCHEMIST, 7),
        (Role.ACOLYTE, 8),
        (Role.FOOL, 9),
    ]
    for role, threshold in special_ladder:
        if num_players >= threshold and len(roles) < num_players:
            roles.append(role)

    while len(roles) < num_players:
        roles.append(Role.TOWNSFOLK)

    roles = roles[:num_players]
    rng.shuffle(roles)
    return roles
