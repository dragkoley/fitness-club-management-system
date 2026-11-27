import unittest
from datetime import date, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from src.database.connection import Base, DatabaseConnection
from src.database.connection import DatabaseConnection
from src.database.orm_models import MemberORM, SubscriptionORM, PaymentORM
from src.database.orm_models import (
    MemberORM,
    TrainerORM,
    TrainingORM,
    ScheduleORM,
    VisitORM,
    LockerORM,
)
from src.services.club_manager import ClubManager
from src.services.club_manager import ClubManager
from src.services.commands import (
    ExecuteMemberRegistration,
    ExecuteSubscriptionSale,
    ExecuteTrainingBooking,
    ExecuteLockerAssignment,
)
from src.services.commands import ExecuteSubscriptionSale
from src.services.pricing import NoDiscount, StudentDiscount, CorporateDiscount


class TestClubManager(unittest.TestCase):
    def setUp(self) -> None:
        self.db = DatabaseConnection.get_instance()
        self.db.engine = create_engine(
            "sqlite:///:memory:",
            echo=False,
            connect_args={"check_same_thread": False},
        )
        self.db.SessionFactory = sessionmaker(bind=self.db.engine)
        Base.metadata.create_all(self.db.engine)

        self.manager = ClubManager()

    def tearDown(self) -> None:
        Base.metadata.drop_all(self.db.engine)

    def test_discount_strategies(self) -> None:
        base_price = 10000

        self.assertEqual(NoDiscount().apply(base_price), 10000)
        self.assertEqual(StudentDiscount().apply(base_price), 8000)
        self.assertEqual(CorporateDiscount().apply(base_price), 8500)

    def test_member_registration_and_duplicate_phone(self) -> None:
        cmd = ExecuteMemberRegistration(
            manager=self.manager,
            full_name="Ivan Ivanov",
            birth_date=date(1998, 5, 12),
            phone="+79991112233",
        )
        first_result = cmd.execute()
        duplicate_result = cmd.execute()

        self.assertTrue(first_result)
        self.assertFalse(duplicate_result)

    def test_sell_subscription_with_discount(self) -> None:
        self.manager.register_member("Anna Smirnova", date(2002, 3, 10), "+79994445566")

        session = self.db.open_session()
        member = session.query(MemberORM).filter_by(phone="+79994445566").first()
        member_id = member.id
        self.db.close_session(session, True)

        sale_cmd = ExecuteSubscriptionSale(
            manager=self.manager,
            member_id=member_id,
            subscription_type="monthly",
            payment_method="card",
            discount_type="student",
        )
        result = sale_cmd.execute()
        self.assertTrue(result)

        session = self.db.open_session()
        updated_member = session.get(MemberORM, member_id)
        self.assertIsNotNone(updated_member.subscription_id)
        self.assertEqual(updated_member.subscription.type, "Monthly")
        self.db.close_session(session, True)

    def test_book_training_success_and_validation(self) -> None:
        self.manager.register_member("Petr Petrov", date(1995, 7, 20), "+79997778899")
        self.manager.register_trainer("Alexey Coach", "+79990001122", "Crossfit", "5 years")
        self.manager.create_training("Morning Crossfit", "Group", 60)

        session = self.db.open_session()
        member_id = session.query(MemberORM).first().id
        trainer_id = session.query(TrainerORM).first().id
        training_id = session.query(TrainingORM).first().id
        self.db.close_session(session, True)

        training_date = date.today() + timedelta(days=1)
        self.manager.create_schedule(training_date, trainer_id, training_id)

        session = self.db.open_session()
        schedule_id = session.query(ScheduleORM).first().id
        self.db.close_session(session, True)

        booking_cmd = ExecuteTrainingBooking(self.manager, member_id=member_id, schedule_id=schedule_id)

        self.assertFalse(booking_cmd.execute())

        self.manager.sell_subscription(member_id, "monthly", "cash", "none")
        self.assertTrue(booking_cmd.execute())

        self.assertFalse(booking_cmd.execute())

    def test_locker_assignment_and_release(self) -> None:
        self.manager.register_member("Elena Volkova", date(1999, 11, 2), "+79993332211")
        self.manager.create_locker("A-101")

        session = self.db.open_session()
        member_id = session.query(MemberORM).first().id
        locker_id = session.query(LockerORM).first().id
        self.db.close_session(session, True)

        assign_cmd = ExecuteLockerAssignment(self.manager, locker_id=locker_id, member_id=member_id)
        self.assertTrue(assign_cmd.execute())

        self.assertFalse(assign_cmd.execute())

        self.assertTrue(self.manager.release_locker(locker_id))


if __name__ == "__main__":
    unittest.main()
