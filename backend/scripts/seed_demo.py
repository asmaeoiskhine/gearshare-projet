"""Seed the development database with reusable GearShare demo accounts and listings.

Run automatically by the Compose "seed" service after the migrations, at each
"docker compose up". To run it again by hand, from the repository root:
    docker compose run --rm seed

DEMO_PASSWORD (at least 12 characters) comes from the .env file.

The password is used only when creating missing demo accounts. Existing accounts are not
modified. This script is idempotent and only adds or updates the named demo records.
"""
import os
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import Avis, Item, Reservation, User

DEMO_USERS = (
    ("alice.demo@example.com", "Alice Démo"),
    ("bastien.demo@example.com", "Bastien Démo"),
    ("camille.demo@example.com", "Camille Démo"),
)

DEMO_ITEMS = (
    (
        "alice.demo@example.com",
        "Tente 2 places",
        "Tente légère, idéale pour un week-end en plein air.",
        "12.00",
        True,
    ),
    (
        "alice.demo@example.com",
        "Perceuse sans fil",
        "Perceuse avec batterie et jeu de mèches.",
        "6.50",
        True,
    ),
    (
        "alice.demo@example.com",
        "Machine à raclette",
        "Appareil 6 personnes, prêt pour les soirées d'hiver.",
        "8.00",
        True,
    ),
    (
        "bastien.demo@example.com",
        "Vélo de ville",
        "Vélo confortable avec antivol et éclairage.",
        "9.00",
        True,
    ),
    (
        "bastien.demo@example.com",
        "Appareil photo",
        "Appareil hybride avec objectif polyvalent.",
        "18.00",
        True,
    ),
    (
        "bastien.demo@example.com",
        "Projecteur portable",
        "Projecteur compact avec câble HDMI.",
        "14.00",
        False,
    ),
    (
        "camille.demo@example.com",
        "Raquettes de tennis",
        "Paire de raquettes avec housses.",
        "7.50",
        True,
    ),
)

DEMO_RESERVATIONS = (
    ("Tente 2 places", "bastien.demo@example.com", date(2027, 1, 10), date(2027, 1, 13), "en_attente"),
    (
        "Perceuse sans fil",
        "camille.demo@example.com",
        date(2027, 1, 12),
        date(2027, 1, 15),
        "en_attente",
    ),
    ("Vélo de ville", "alice.demo@example.com", date(2027, 2, 4), date(2027, 2, 7), "active"),
    (
        "Raquettes de tennis",
        "bastien.demo@example.com",
        date(2026, 12, 10),
        date(2026, 12, 12),
        "terminee",
    ),
)


def main() -> None:
    password = os.environ.get("DEMO_PASSWORD", "")
    if len(password) < 12:
        raise RuntimeError("Définissez DEMO_PASSWORD avec au moins 12 caractères.")

    with SessionLocal.begin() as db:
        emails = [email for email, _ in DEMO_USERS]
        users = {
            user.email: user
            for user in db.scalars(select(User).where(User.email.in_(emails)))
        }
        for email, display_name in DEMO_USERS:
            if email not in users:
                user = User(
                    email=email,
                    display_name=display_name,
                    password_hash=hash_password(password),
                )
                db.add(user)
                users[email] = user
        db.flush()

        items: dict[str, Item] = {}
        for owner_email, title, description, price, available in DEMO_ITEMS:
            owner = users[owner_email]
            item = db.scalar(
                select(Item).where(Item.owner_id == owner.id, Item.titre == title)
            )
            if item is None:
                item = Item(
                    owner_id=owner.id,
                    titre=title,
                    description=description,
                    tarif_jour=Decimal(price),
                    disponible=available,
                )
                db.add(item)
            items[title] = item
        db.flush()

        reservations: dict[tuple[str, str], Reservation] = {}
        for title, borrower_email, start, end, status in DEMO_RESERVATIONS:
            item = items[title]
            borrower = users[borrower_email]
            reservation = db.scalar(
                select(Reservation).where(
                    Reservation.item_id == item.id,
                    Reservation.borrower_id == borrower.id,
                    Reservation.date_debut == start,
                    Reservation.date_fin == end,
                )
            )
            if reservation is None:
                reservation = Reservation(
                    item_id=item.id,
                    borrower_id=borrower.id,
                    date_debut=start,
                    date_fin=end,
                    statut=status,
                )
                db.add(reservation)
            reservations[(title, borrower_email)] = reservation
        db.flush()

        completed = reservations[("Raquettes de tennis", "bastien.demo@example.com")]
        review_exists = db.scalar(
            select(Avis.id).where(Avis.reservation_id == completed.id)
        )
        if review_exists is None:
            db.add(
                Avis(
                    reservation_id=completed.id,
                    note=5,
                    commentaire="Matériel en excellent état, merci !",
                )
            )

        demo_user_ids = [user.id for user in users.values()]
        item_count = db.scalar(
            select(func.count()).select_from(Item).where(Item.owner_id.in_(demo_user_ids))
        )
        reservation_count = db.scalar(
            select(func.count())
            .select_from(Reservation)
            .where(Reservation.borrower_id.in_(demo_user_ids))
        )

    print(f"Données de démonstration prêtes : {len(users)} comptes, {item_count} objets, {reservation_count} réservations.")
    print("Comptes : alice.demo@example.com, bastien.demo@example.com, camille.demo@example.com")
    print("Mot de passe partagé des comptes de démonstration : DEMO_PASSWORD")


if __name__ == "__main__":
    main()
