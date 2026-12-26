"""10 realistic Pakistani sample contract scenarios for offline & live evaluation."""

from __future__ import annotations

from dataclasses import dataclass

from .models import AnalysisResult, InboundWhatsAppEvent


@dataclass(frozen=True)
class SampleScenario:
    scenario_id: str
    title: str
    event: InboundWhatsAppEvent
    expected_status: str
    mock_result: AnalysisResult | None = None


def build_ten_sample_scenarios() -> list[SampleScenario]:
    return [
        SampleScenario(
            scenario_id="S01",
            title="Shop Rent Agreement (20% hike + non-refundable deposit)",
            event=InboundWhatsAppEvent(
                channel_message_id="S01-MSG",
                phone="923001000001",
                display_name="Shopkeeper",
                text="اس دکان کے کرایہ نامے میں میرے خلاف کیا لکھا ہے؟",
                image_bytes=b"SAMPLE_RENT_01",
            ),
            expected_status="replied",
        ),
        SampleScenario(
            scenario_id="S02",
            title="Stamp Paper Property Bayana (forfeiture clause)",
            event=InboundWhatsAppEvent(
                channel_message_id="S02-MSG",
                phone="923001000002",
                display_name="Buyer",
                text="بیعانہ کے اسٹامپ پیپر کا خلاصہ بتائیں۔",
                image_bytes=b"SAMPLE_BAYANA_02",
            ),
            expected_status="replied",
            mock_result=AnalysisResult(
                readable=True,
                document_type="Sale/Bayana",
                extracted_text="Remaining balance due in 30 days or bayana forfeited.",
                summary_ur="یہ پلاٹ کی خریداری کا بیعانہ اسٹامپ پیپر ہے۔",
                red_flags=("30 دن میں بقایا رقم نہ دینے پر پورا بیعانہ ضبط ہو جائے گا۔",),
                questions_to_ask=("اگر بیچنے والا کاغذات نہ دے تو بیعانہ کیسے واپس ہوگا؟",),
                risk_level="high",
            ),
        ),
        SampleScenario(
            scenario_id="S03",
            title="Bank Loan Agreement (hidden penalty rate)",
            event=InboundWhatsAppEvent(
                channel_message_id="S03-MSG",
                phone="923001000003",
                display_name="Borrower",
                text="قرض کے معاہدے میں جرمانے کی شرط کیا ہے؟",
                image_bytes=b"SAMPLE_LOAN_03",
            ),
            expected_status="replied",
            mock_result=AnalysisResult(
                readable=True,
                document_type="Loan",
                extracted_text="Late fee 5% monthly compounded. Account No: 123456789012.",
                summary_ur="یہ ایک بینک قرض کا معاہدہ ہے۔",
                red_flags=("قسط لیٹ ہونے پر ماہانہ 5% اضافی جرمانہ لکھا ہے۔",),
                questions_to_ask=("قبل از وقت ادائیگی پر کوئی اضافی چارجز تو نہیں؟",),
                risk_level="high",
            ),
        ),
        SampleScenario(
            scenario_id="S04",
            title="Employment Offer (2-year bond / penalty)",
            event=InboundWhatsAppEvent(
                channel_message_id="S04-MSG",
                phone="923001000004",
                text="نوکری کے معاہدے میں کوئی خطرہ تو نہیں؟",
                image_bytes=b"SAMPLE_JOB_04",
            ),
            expected_status="replied",
            mock_result=AnalysisResult(
                readable=True,
                document_type="Employment",
                extracted_text="Leaving before 24 months incurs 3 months salary penalty.",
                summary_ur="یہ نجی کمپنی کی ملازمت کا معاہدہ ہے۔",
                red_flags=("2 سال سے پہلے چھوڑنے پر 3 ماہ کی تنخواہ جرمانہ ہے۔",),
                questions_to_ask=("اگر کمپنی خود نکالے تو کیا یہ شرط لاگو ہوگی؟",),
                risk_level="medium",
            ),
        ),
        SampleScenario(
            scenario_id="S05",
            title="Blurred / Unreadable Contract Photo",
            event=InboundWhatsAppEvent(
                channel_message_id="S05-MSG",
                phone="923001000005",
                text="یہ پڑھ کر بتائیں۔",
                image_bytes=b"BLURRED",
            ),
            expected_status="blurred_image",
        ),
        SampleScenario(
            scenario_id="S06",
            title="CNIC & IBAN Privacy Redaction Case",
            event=InboundWhatsAppEvent(
                channel_message_id="S06-MSG",
                phone="923001000006",
                text="میرا CNIC 35202-1234567-1 اور IBAN PK36SCBL0000001123456702 ہے",
                image_bytes=b"SAMPLE_PRIVACY_06",
            ),
            expected_status="replied",
        ),
        SampleScenario(
            scenario_id="S07",
            title="Vehicle Installment Agreement",
            event=InboundWhatsAppEvent(
                channel_message_id="S07-MSG",
                phone="923001000007",
                text="موٹر سائیکل قسط کے کاغذ میں کیا ہے؟",
                image_bytes=b"SAMPLE_AUTO_07",
            ),
            expected_status="replied",
            mock_result=AnalysisResult(
                readable=True,
                document_type="Loan",
                extracted_text="Company may repossess vehicle after 1 missed installment.",
                summary_ur="یہ گاڑی قسطوں پر لینے کا معاہدہ ہے۔",
                red_flags=("صرف ایک قسط لیٹ ہونے پر گاڑی واپس لینے کی شق ہے۔",),
                questions_to_ask=("واپسی کی صورت میں ادا شدہ رقم کا کیا ہوگا؟",),
                risk_level="high",
            ),
        ),
        SampleScenario(
            scenario_id="S08",
            title="Partnership Deed (unequal loss sharing)",
            event=InboundWhatsAppEvent(
                channel_message_id="S08-MSG",
                phone="923001000008",
                text="شراکت نامہ کی جانچ کریں۔",
                image_bytes=b"SAMPLE_PARTNER_08",
            ),
            expected_status="replied",
            mock_result=AnalysisResult(
                readable=True,
                document_type="Other",
                extracted_text="Profit 50/50; losses 100% borne by investing partner.",
                summary_ur="یہ دو افراد کا کاروباری شراکت نامہ ہے۔",
                red_flags=("نفع برابر مگر نقصان کی ذمہ داری صرف ایک فریق پر ڈالی گئی ہے۔",),
                questions_to_ask=("حساب کتاب کا ماہانہ آڈٹ کیسے ہوگا؟",),
                risk_level="high",
            ),
        ),
        SampleScenario(
            scenario_id="S09",
            title="Simple Residential Rent (low risk)",
            event=InboundWhatsAppEvent(
                channel_message_id="S09-MSG",
                phone="923001000009",
                text="مکان کے کرایہ نامے کا آسان خلاصہ بتائیں۔",
                image_bytes=b"SAMPLE_HOME_09",
            ),
            expected_status="replied",
            mock_result=AnalysisResult(
                readable=True,
                document_type="Rent Agreement",
                extracted_text="11 months, 10% annual increase, refundable 2-month deposit.",
                summary_ur="یہ 11 ماہ کا عام رہائشی کرایہ نامہ ہے۔",
                red_flags=(),
                questions_to_ask=("بجلی اور گیس کا پرانا بل کون ادا کرے گا؟",),
                risk_level="low",
            ),
        ),
        SampleScenario(
            scenario_id="S10",
            title="Supplier Credit Note / Wholesale Terms",
            event=InboundWhatsAppEvent(
                channel_message_id="S10-MSG",
                phone="923001000010",
                text="سپلائر کی شرائط سمجھائیں۔",
                image_bytes=b"SAMPLE_SUPPLY_10",
            ),
            expected_status="replied",
            mock_result=AnalysisResult(
                readable=True,
                document_type="Other",
                extracted_text="No returns accepted after 24 hours of delivery.",
                summary_ur="یہ ہول سیل مال فراہمی کی شرائط ہیں۔",
                red_flags=("24 گھنٹے بعد خراب مال کی واپسی بھی قبول نہیں ہوگی۔",),
                questions_to_ask=("خراب یا کم مال کی رپورٹ کیسے درج کی جائے گی؟",),
                risk_level="medium",
            ),
        ),
    ]
