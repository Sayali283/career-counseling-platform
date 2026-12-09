import json
import os

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from career.models import (
    Course,
    Domain,
    DomainQuestion,
    InterestOption,
    InterestQuestion,
    RoadmapMilestone,
)


class Command(BaseCommand):
    help = "Idempotently seed sanitized curriculum data (domains, questions, options, courses, roadmap milestones)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--path",
            default=os.path.join(settings.BASE_DIR, "career", "fixtures", "curriculum_seed.json"),
            help="Path to the curriculum_seed.json file.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        seed_path = options["path"]
        with open(seed_path, "r", encoding="utf-8") as f:
            payload = json.load(f)

        domain_map = {}
        for item in payload.get("domains", []):
            domain, _ = Domain.objects.update_or_create(
                DomainID=item["DomainID"],
                defaults={"DomainName": item["DomainName"]},
            )
            domain_map[domain.DomainID] = domain

        for item in payload.get("courses", []):
            Course.objects.update_or_create(
                id=item["id"],
                defaults={
                    "title": item["title"],
                    "description": item["description"],
                    "domain": item["domain"],
                    "link": item["link"],
                    "image": item.get("image"),
                },
            )

        existing_dq = set(
            DomainQuestion.objects.values_list("Domain_id", "QuestionNumber")
        )
        new_dqs = []
        for item in payload.get("domain_questions", []):
            key = (item["Domain_id"], item["QuestionNumber"])
            if key in existing_dq or item["Domain_id"] not in domain_map:
                continue
            new_dqs.append(
                DomainQuestion(
                    Domain=domain_map[item["Domain_id"]],
                    QuestionNumber=item["QuestionNumber"],
                    QuestionText=item.get("QuestionText"),
                    OptionA=item.get("OptionA"),
                    OptionB=item.get("OptionB"),
                    OptionC=item.get("OptionC"),
                    OptionD=item.get("OptionD"),
                    CorrectAnswer=item.get("CorrectAnswer"),
                    Explanation=item.get("Explanation"),
                )
            )
        if new_dqs:
            DomainQuestion.objects.bulk_create(new_dqs, batch_size=500)

        question_by_num = {}
        for idx, item in enumerate(payload.get("interest_questions", []), start=1):
            question, _ = InterestQuestion.objects.update_or_create(
                question_no=item["question_no"],
                defaults={"question_text": item["question_text"]},
            )
            question_by_num[idx] = question

        for item in payload.get("interest_options", []):
            question = question_by_num.get(item["question_id"])
            if not question:
                continue
            domain = domain_map.get(item.get("domain_id"))
            InterestOption.objects.update_or_create(
                question=question,
                option_label=item["option_label"],
                defaults={
                    "option_text": item["option_text"],
                    "domain": domain,
                },
            )

        for item in payload.get("roadmap_milestones", []):
            domain = domain_map.get(item.get("domain_id"))
            if not domain:
                continue
            RoadmapMilestone.objects.update_or_create(
                domain=domain,
                level=item["level"],
                order=item["order"],
                defaults={
                    "title": item["title"],
                    "summary": item["summary"],
                    "details_html": item["details_html"],
                },
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Seed complete: {Domain.objects.count()} domains, "
                f"{DomainQuestion.objects.count()} domain questions, "
                f"{InterestQuestion.objects.count()} interest questions, "
                f"{InterestOption.objects.count()} interest options, "
                f"{Course.objects.count()} courses, "
                f"{RoadmapMilestone.objects.count()} roadmap milestones."
            )
        )
