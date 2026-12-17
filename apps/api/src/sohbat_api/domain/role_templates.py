"""The twelve role templates Resana ships for practice (spec §3 "تمرین کارجو"), in Persian and
English. Each is turned into a locked ``KitVersion`` owned by Resana at startup (see
``services.templates``). Questions are job-related; every question has one role-specific follow-up
and gets the three generic follow-ups (own role, result, what changed) on top, at most four.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CompDef:
    key: str
    fa: str
    en: str
    focus_fa: str  # what "good" looks like for this competency (used in the rubric anchors)
    focus_en: str


@dataclass(frozen=True, slots=True)
class QDef:
    comp: str
    type: str  # behavioral | technical | situational
    fa: str
    en: str
    probe_fa: str
    probe_en: str


@dataclass(frozen=True, slots=True)
class RoleDef:
    key: str
    type: str  # behavioral | technical | mixed
    title_fa: str
    title_en: str
    summary_fa: str
    summary_en: str
    comps: tuple[CompDef, ...]
    questions: tuple[QDef, ...]


def C(key: str, fa: str, en: str, focus_fa: str, focus_en: str) -> CompDef:  # noqa: N802
    return CompDef(key, fa, en, focus_fa, focus_en)


def Q(comp: str, type_: str, fa: str, en: str, pfa: str, pen: str) -> QDef:  # noqa: N802
    return QDef(comp, type_, fa, en, pfa, pen)


ROLES: tuple[RoleDef, ...] = (
    RoleDef(
        "customer_support",
        "behavioral",
        "کارشناس پشتیبانی مشتری",
        "Customer Support Specialist",
        "مشتری ناراضی، پیگیری تیکت و نوشتن پاسخ روشن",
        "An unhappy customer, ticket follow-up and clear written replies",
        (
            C(
                "problem",
                "حل مسئله‌ی مشتری",
                "Customer problem solving",
                "ریشه‌ی مشکل را پیدا می‌کند، مراحل را به ترتیب می‌گوید و تا حل‌شدن پیگیری می‌کند",
                "finds the root cause, explains the steps in order and follows up until it is solved",
            ),
            C(
                "empathy",
                "همدلی و آرام‌سازی",
                "Empathy and de-escalation",
                "احساس مشتری را می‌پذیرد، آرام می‌ماند و گفت‌وگو را به راه‌حل برمی‌گرداند",
                "acknowledges the customer's feelings, stays calm and steers back to a solution",
            ),
            C(
                "writing",
                "ارتباط مکتوب",
                "Written communication",
                "پیام کوتاه، مؤدبانه و بدون ابهام می‌نویسد و گام بعدی را می‌گوید",
                "writes short, polite, unambiguous messages and states the next step",
            ),
            C(
                "ownership",
                "مسئولیت‌پذیری",
                "Ownership",
                "تا نتیجه پیگیری می‌کند و خطای خود را می‌پذیرد",
                "follows through to the outcome and owns mistakes",
            ),
        ),
        (
            Q(
                "problem",
                "behavioral",
                "از موردی بگو که مشتری مشکل پیچیده‌ای داشت و راه‌حل از اول روشن نبود. چه کردی؟",
                "Tell me about a customer with a complicated problem where the fix was not obvious at first. What did you do?",
                "برای پیدا کردن علت چه چیزهایی را بررسی کردی؟",
                "What did you check to find the cause?",
            ),
            Q(
                "empathy",
                "behavioral",
                "یک بار با مشتری خیلی عصبانی صحبت کرده‌ای؟ چطور مدیریتش کردی؟",
                "Describe a time you spoke to a very angry customer. How did you handle it?",
                "اولین جمله‌ات به او چه بود؟",
                "What was the first thing you said to them?",
            ),
            Q(
                "writing",
                "situational",
                "فرض کن مشتری می‌پرسد چرا سفارشش دو روز دیر شده و هنوز علتش را نمی‌دانی. چه پیامی برایش می‌نویسی؟",
                "A customer asks why their order is two days late and you do not know the cause yet. What message do you write?",
                "چه چیزی را به او قول می‌دهی و چه چیزی را نه؟",
                "What do you promise them, and what do you not?",
            ),
            Q(
                "ownership",
                "behavioral",
                "از اشتباهی بگو که در کارت با مشتری کردی. چه شد و بعد چه کردی؟",
                "Tell me about a mistake you made with a customer. What happened and what did you do next?",
                "چه چیزی را بعد از آن تغییر دادی؟",
                "What did you change afterwards?",
            ),
            Q(
                "problem",
                "situational",
                "چند تیکت هم‌زمان باز است و مشتریان منتظرند. چطور اولویت می‌دهی؟",
                "Several tickets are open at once and customers are waiting. How do you prioritise?",
                "کدام را اول می‌بندی و چرا؟",
                "Which one do you close first, and why?",
            ),
        ),
    ),
    RoleDef(
        "sales",
        "behavioral",
        "کارشناس فروش",
        "Sales Representative",
        "کشف نیاز، مذاکره و مدیریت مخالفت مشتری",
        "Discovering needs, negotiating and handling objections",
        (
            C(
                "discovery",
                "کشف نیاز مشتری",
                "Needs discovery",
                "سؤال‌های باز می‌پرسد و پیشنهاد را به نیاز واقعی وصل می‌کند",
                "asks open questions and ties the offer to the real need",
            ),
            C(
                "negotiation",
                "مذاکره",
                "Negotiation",
                "ارزش را قبل از قیمت می‌گوید و معامله‌ی دوطرفه می‌بندد",
                "states value before price and closes a deal that works for both sides",
            ),
            C(
                "resilience",
                "پایداری در برابر رد شدن",
                "Resilience",
                "بعد از شکست تحلیل می‌کند و دوباره تلاش می‌کند",
                "analyses a lost deal and tries again",
            ),
            C(
                "planning",
                "برنامه‌ریزی و پیگیری",
                "Planning and follow-up",
                "پیگیری‌ها را ثبت می‌کند و هدف عددی را برنامه‌ریزی می‌کند",
                "logs follow-ups and plans against a numeric target",
            ),
        ),
        (
            Q(
                "discovery",
                "behavioral",
                "از فروشی بگو که مشتری اول مطمئن نبود. چطور نیازش را فهمیدی؟",
                "Tell me about a sale where the customer was unsure at first. How did you learn what they needed?",
                "مهم‌ترین سؤالی که پرسیدی چه بود؟",
                "What was the most important question you asked?",
            ),
            Q(
                "negotiation",
                "behavioral",
                "مشتری تخفیف بیشتری می‌خواست. چه کردی؟",
                "A customer wanted a bigger discount. What did you do?",
                "چه چیزی در عوض خواستی؟",
                "What did you ask for in return?",
            ),
            Q(
                "resilience",
                "behavioral",
                "آخرین معامله‌ای که از دست دادی را توضیح بده. چه یاد گرفتی؟",
                "Describe the last deal you lost. What did you learn?",
                "اگر دوباره بود چه چیزی را عوض می‌کردی؟",
                "What would you change if you did it again?",
            ),
            Q(
                "planning",
                "situational",
                "یک هدف فروش ماهانه به تو داده‌اند و نیمه‌ی ماه عقبی. چه می‌کنی؟",
                "You are given a monthly sales target and you are behind at mid-month. What do you do?",
                "از کدام مشتریان شروع می‌کنی؟",
                "Which customers do you start with?",
            ),
            Q(
                "discovery",
                "situational",
                "مشتری می‌گوید «فکر می‌کنم گران است». چه جوابی می‌دهی؟",
                'A customer says "I think it\'s expensive". How do you respond?',
                "قبل از جواب چه چیزی می‌پرسی؟",
                "What do you ask before answering?",
            ),
        ),
    ),
    RoleDef(
        "accounting",
        "mixed",
        "حسابدار",
        "Accountant",
        "دقت، بستن حساب‌ها و توضیح اختلاف‌ها",
        "Accuracy, closing the books and explaining differences",
        (
            C(
                "accuracy",
                "دقت و کنترل",
                "Accuracy and control",
                "کار را دوباره کنترل می‌کند و اختلاف را تا ریشه دنبال می‌کند",
                "double-checks and traces a difference to its source",
            ),
            C(
                "knowledge",
                "دانش حسابداری",
                "Accounting knowledge",
                "مفاهیم را درست و با مثال توضیح می‌دهد",
                "explains concepts correctly with an example",
            ),
            C(
                "deadlines",
                "مدیریت مهلت‌ها",
                "Managing deadlines",
                "برای پایان ماه برنامه دارد و اولویت‌ها را روشن می‌کند",
                "plans for month end and makes priorities explicit",
            ),
            C(
                "communication",
                "توضیح به غیرحسابدار",
                "Explaining to non-accountants",
                "اعداد را ساده و بی‌ابهام توضیح می‌دهد",
                "explains figures simply and unambiguously",
            ),
        ),
        (
            Q(
                "accuracy",
                "behavioral",
                "از موردی بگو که در حساب‌ها اختلافی پیدا کردی. چطور ردش را گرفتی؟",
                "Tell me about a time you found a discrepancy in the accounts. How did you trace it?",
                "از کجا شروع کردی؟",
                "Where did you start?",
            ),
            Q(
                "knowledge",
                "technical",
                "فرق بین حساب‌های دریافتنی و پرداختنی را به زبان ساده و با یک مثال بگو.",
                "Explain the difference between accounts receivable and accounts payable in plain words, with an example.",
                "اگر مشتری دیر پرداخت کند چه اتفاقی در صورت‌ها می‌افتد؟",
                "What happens in the statements if a customer pays late?",
            ),
            Q(
                "deadlines",
                "behavioral",
                "پایان ماه چند کار هم‌زمان داشتی. چطور برنامه‌ریزی کردی؟",
                "At month end you had several tasks at once. How did you plan them?",
                "کدام کار را به تعویق انداختی و چرا؟",
                "Which task did you postpone, and why?",
            ),
            Q(
                "communication",
                "situational",
                "مدیری که حسابداری نمی‌داند می‌پرسد چرا سود دفتری با پول نقد فرق دارد. چه می‌گویی؟",
                "A manager who is not an accountant asks why profit on paper differs from cash. What do you say?",
                "چه مثالی می‌زنی؟",
                "What example do you use?",
            ),
            Q(
                "knowledge",
                "technical",
                "مراحل بستن حساب‌ها در پایان ماه را به ترتیب بگو.",
                "Walk me through the steps of a month-end close, in order.",
                "کدام مرحله بیشتر خطا دارد؟",
                "Which step is most error-prone?",
            ),
        ),
    ),
    RoleDef(
        "backend_engineer",
        "mixed",
        "مهندس بک‌اند",
        "Backend Engineer",
        "طراحی API، دیتابیس و عیب‌یابی",
        "API design, databases and debugging",
        (
            C(
                "design",
                "طراحی سیستم",
                "System design",
                "نیازمندی‌ها را روشن می‌کند و مبادله‌ها را با دلیل می‌گوید",
                "clarifies requirements and explains trade-offs with reasons",
            ),
            C(
                "debugging",
                "عیب‌یابی",
                "Debugging",
                "فرضیه می‌سازد، شواهد جمع می‌کند و ریشه‌ی علت را پیدا می‌کند",
                "forms hypotheses, gathers evidence and finds the root cause",
            ),
            C(
                "data",
                "دانش داده و پایگاه داده",
                "Data and databases",
                "ایندکس، تراکنش و مدل‌سازی را درست توضیح می‌دهد",
                "explains indexes, transactions and modelling correctly",
            ),
            C(
                "teamwork",
                "کار تیمی و بازبینی کد",
                "Teamwork and code review",
                "بازخورد می‌دهد و می‌پذیرد و با تیم هماهنگ می‌ماند",
                "gives and takes feedback and stays aligned with the team",
            ),
        ),
        (
            Q(
                "debugging",
                "behavioral",
                "از باگی بگو که تولید را خراب کرد و علتش را پیدا کردی. گام‌به‌گام چه کردی؟",
                "Tell me about a production bug you tracked down. What did you do, step by step?",
                "چطور مطمئن شدی علت واقعی همین بود؟",
                "How did you confirm it was the real cause?",
            ),
            Q(
                "design",
                "technical",
                "یک سرویس کوتاه‌کننده‌ی لینک را طراحی کن. چه سؤال‌هایی می‌پرسی و چه تصمیم‌هایی می‌گیری؟",
                "Design a URL-shortener service. What do you ask and what do you decide?",
                "اگر ترافیک ده برابر شود چه چیزی اول می‌شکند؟",
                "What breaks first if traffic grows ten times?",
            ),
            Q(
                "data",
                "technical",
                "ایندکس در پایگاه داده چه کار می‌کند و چه هزینه‌ای دارد؟ کی ایندکس نمی‌گذاری؟",
                "What does a database index do and what does it cost? When would you not add one?",
                "یک کوئری کند را چطور بررسی می‌کنی؟",
                "How do you investigate a slow query?",
            ),
            Q(
                "teamwork",
                "behavioral",
                "از بازبینی کدی بگو که با همکارت اختلاف‌نظر داشتی. چطور حلش کردید؟",
                "Tell me about a code review where you disagreed with a colleague. How did you resolve it?",
                "چه چیزی نظرت را عوض کرد؟",
                "What changed your mind?",
            ),
            Q(
                "design",
                "technical",
                "تفاوت تراکنش و صف پیام را بگو و بگو کدام را برای ثبت سفارش و ارسال پیامک انتخاب می‌کنی.",
                "Explain the difference between a database transaction and a message queue, and say which you would use for placing an order and sending an SMS.",
                "اگر پیامک دو بار ارسال شود چه می‌شود؟",
                "What happens if the SMS is sent twice?",
            ),
        ),
    ),
    RoleDef(
        "frontend_engineer",
        "mixed",
        "مهندس فرانت‌اند",
        "Frontend Engineer",
        "رابط کاربری، کارایی و دسترس‌پذیری",
        "User interfaces, performance and accessibility",
        (
            C(
                "craft",
                "مهارت فنی فرانت‌اند",
                "Frontend craft",
                "ساختار کامپوننت، وضعیت و رندر را درست توضیح می‌دهد",
                "explains component structure, state and rendering correctly",
            ),
            C(
                "performance",
                "کارایی و دسترس‌پذیری",
                "Performance and accessibility",
                "اندازه می‌گیرد، بهینه می‌کند و دسترس‌پذیری را جدی می‌گیرد",
                "measures, optimises and takes accessibility seriously",
            ),
            C(
                "collaboration",
                "همکاری با طراح و بک‌اند",
                "Working with design and backend",
                "ابهام را زود مطرح می‌کند و توافق را مستند می‌کند",
                "raises ambiguity early and documents agreements",
            ),
            C(
                "debugging",
                "عیب‌یابی",
                "Debugging",
                "مشکل را کوچک و تکرارپذیر می‌کند",
                "reduces a problem to a small reproducible case",
            ),
        ),
        (
            Q(
                "craft",
                "technical",
                "فرق وضعیت محلی و وضعیت سراسری در یک اپ React چیست و کی کدام را انتخاب می‌کنی؟",
                "What is the difference between local and global state in a React app, and when do you choose each?",
                "چه مشکلی با وضعیت سراسری زیاد پیش می‌آید؟",
                "What goes wrong with too much global state?",
            ),
            Q(
                "performance",
                "behavioral",
                "از صفحه‌ای بگو که کند بود و سریعش کردی. چه اندازه‌ای گرفتی و چه تغییر دادی؟",
                "Tell me about a slow page you made faster. What did you measure and what did you change?",
                "چقدر بهتر شد؟",
                "How much better did it get?",
            ),
            Q(
                "performance",
                "technical",
                "چطور مطمئن می‌شوی یک فرم برای کاربر صفحه‌خوان و فقط با صفحه‌کلید قابل استفاده است؟",
                "How do you make sure a form works for screen-reader users and with the keyboard only?",
                "چه چیزی را تست می‌کنی؟",
                "What do you test?",
            ),
            Q(
                "collaboration",
                "behavioral",
                "طراح چیزی خواسته که اجرایش سخت بود. چه کردی؟",
                "A designer asked for something hard to build. What did you do?",
                "چه جایگزینی پیشنهاد دادی؟",
                "What alternative did you propose?",
            ),
            Q(
                "debugging",
                "behavioral",
                "باگی را توضیح بده که فقط در یک مرورگر یا دستگاه رخ می‌داد.",
                "Describe a bug that only happened in one browser or device.",
                "چطور تکرارش کردی؟",
                "How did you reproduce it?",
            ),
        ),
    ),
    RoleDef(
        "call_center",
        "behavioral",
        "اپراتور مرکز تماس",
        "Call Center Agent",
        "تماس‌های پرحجم، آرامش و رعایت اسکریپت",
        "High call volume, composure and following the script",
        (
            C(
                "listening",
                "گوش دادن فعال",
                "Active listening",
                "خلاصه می‌کند و می‌پرسد تا مطمئن شود درست فهمیده",
                "summarises and checks understanding",
            ),
            C(
                "composure",
                "آرامش زیر فشار",
                "Composure under pressure",
                "در تماس‌های سخت آرام و مؤدب می‌ماند",
                "stays calm and polite on hard calls",
            ),
            C(
                "process",
                "رعایت فرایند",
                "Following the process",
                "اسکریپت و قواعد را رعایت می‌کند و موارد خاص را ارجاع می‌دهد",
                "follows scripts and rules and escalates special cases",
            ),
            C(
                "speed",
                "کارایی و دقت ثبت",
                "Efficiency and accurate records",
                "سریع و درست ثبت می‌کند",
                "records quickly and correctly",
            ),
        ),
        (
            Q(
                "listening",
                "behavioral",
                "از تماسی بگو که مشتری مشکلش را درست توضیح نمی‌داد. چطور فهمیدی چه می‌خواهد؟",
                "Tell me about a call where the customer could not explain the problem clearly. How did you find out what they needed?",
                "چه سؤال‌هایی پرسیدی؟",
                "Which questions did you ask?",
            ),
            Q(
                "composure",
                "behavioral",
                "تماسی را توضیح بده که مشتری فریاد می‌زد. چه کردی؟",
                "Describe a call where the customer was shouting. What did you do?",
                "بعد از تماس چه حسی داشتی و چه کردی؟",
                "How did you feel afterwards and what did you do?",
            ),
            Q(
                "process",
                "situational",
                "مشتری چیزی می‌خواهد که طبق قوانین شرکت ممکن نیست. چه می‌گویی؟",
                "A customer wants something company rules do not allow. What do you say?",
                "چه گزینه‌ای به او پیشنهاد می‌دهی؟",
                "What option do you offer instead?",
            ),
            Q(
                "speed",
                "behavioral",
                "یک روز شلوغ را توصیف کن. چطور سرعت و دقت را نگه داشتی؟",
                "Describe a very busy day. How did you keep both speed and accuracy?",
                "چه چیزی را کنار گذاشتی؟",
                "What did you let go?",
            ),
            Q(
                "composure",
                "situational",
                "سه تماس پشت سر هم ناراضی بود. برای تماس چهارم چه می‌کنی؟",
                "Three calls in a row were unhappy. What do you do for the fourth?",
                "چطور خودت را آماده می‌کنی؟",
                "How do you reset yourself?",
            ),
        ),
    ),
    RoleDef(
        "product_manager",
        "mixed",
        "مدیر محصول",
        "Product Manager",
        "اولویت‌بندی، کشف مسئله و سنجش اثر",
        "Prioritisation, problem discovery and measuring impact",
        (
            C(
                "discovery",
                "کشف مسئله",
                "Problem discovery",
                "از کاربر شروع می‌کند و فرض‌ها را آزمایش می‌کند",
                "starts from the user and tests assumptions",
            ),
            C(
                "priority",
                "اولویت‌بندی",
                "Prioritisation",
                "با معیار روشن و پذیرش مبادله‌ها اولویت می‌دهد",
                "prioritises with explicit criteria and accepts trade-offs",
            ),
            C(
                "metrics",
                "سنجش اثر",
                "Measuring impact",
                "معیار موفقیت را قبل از ساخت تعریف می‌کند",
                "defines success before building",
            ),
            C(
                "stakeholders",
                "هماهنگی ذی‌نفعان",
                "Stakeholder alignment",
                "با تیم‌ها شفاف و محترمانه توافق می‌کند",
                "aligns teams transparently and respectfully",
            ),
        ),
        (
            Q(
                "discovery",
                "behavioral",
                "از مسئله‌ای بگو که از گفت‌وگو با کاربران کشف کردی. چه فرضی را اشتباه فهمیدی؟",
                "Tell me about a problem you found by talking to users. Which assumption turned out wrong?",
                "با چند نفر صحبت کردی؟",
                "How many people did you talk to?",
            ),
            Q(
                "priority",
                "situational",
                "ده درخواست داری و ظرفیت تیم برای سه تاست. چطور انتخاب می‌کنی؟",
                "You have ten requests and capacity for three. How do you choose?",
                "با کسی که درخواستش حذف شد چه می‌گویی؟",
                "What do you tell the person whose request was cut?",
            ),
            Q(
                "metrics",
                "behavioral",
                "قابلیتی را که ساختی چطور سنجیدی؟ نتیجه چه بود؟",
                "How did you measure a feature you shipped? What was the result?",
                "اگر نتیجه بد بود چه می‌کردی؟",
                "What would you have done if the result was poor?",
            ),
            Q(
                "stakeholders",
                "behavioral",
                "از اختلافی بگو که با مهندسی یا فروش داشتی. چطور حلش کردی؟",
                "Tell me about a disagreement with engineering or sales. How did you resolve it?",
                "چه چیزی را کنار گذاشتی؟",
                "What did you give up?",
            ),
            Q(
                "metrics",
                "technical",
                "برای یک اپ سفارش غذا، شاخص اصلی موفقیت را چه می‌گذاری و چرا؟",
                "For a food-ordering app, what would your main success metric be, and why?",
                "چه شاخص مخالفی را کنار آن می‌پایی؟",
                "Which counter-metric would you watch with it?",
            ),
        ),
    ),
    RoleDef(
        "designer",
        "mixed",
        "طراح تجربه‌ی کاربری",
        "UX/UI Designer",
        "فرایند طراحی، بازخورد و تست کاربرپذیری",
        "Design process, feedback and usability testing",
        (
            C(
                "process",
                "فرایند طراحی",
                "Design process",
                "از مسئله تا راه‌حل را با دلیل توضیح می‌دهد",
                "explains the path from problem to solution with reasons",
            ),
            C(
                "research",
                "پژوهش و تست",
                "Research and testing",
                "با کاربر واقعی تست می‌کند و از یافته‌ها استفاده می‌کند",
                "tests with real users and uses the findings",
            ),
            C(
                "feedback",
                "پذیرش بازخورد",
                "Taking feedback",
                "بازخورد را می‌شنود و دلیل تصمیم را روشن می‌گوید",
                "listens to feedback and states the reason for a decision",
            ),
            C(
                "craft",
                "جزئیات و دسترس‌پذیری",
                "Craft and accessibility",
                "به تباین، اندازه و حالت‌های مختلف توجه دارد",
                "attends to contrast, sizes and states",
            ),
        ),
        (
            Q(
                "process",
                "behavioral",
                "یکی از پروژه‌هایت را از اول تا آخر توضیح بده. مسئله چه بود و چطور به طرح نهایی رسیدی؟",
                "Walk me through one project from start to finish. What was the problem and how did you reach the final design?",
                "کدام طرح را کنار گذاشتی و چرا؟",
                "Which design did you drop, and why?",
            ),
            Q(
                "research",
                "behavioral",
                "تست کاربرپذیری‌ای را بگو که طرحت را عوض کرد.",
                "Tell me about a usability test that changed your design.",
                "چند نفر را دیدی و چه یافتی؟",
                "How many people did you see and what did you find?",
            ),
            Q(
                "feedback",
                "behavioral",
                "وقتی مدیر یا مهندس طرحت را نپسندید چه کردی؟",
                "What did you do when a manager or an engineer did not like your design?",
                "چه چیزی را پذیرفتی؟",
                "What did you accept?",
            ),
            Q(
                "craft",
                "technical",
                "چطور مطمئن می‌شوی یک رابط برای افراد کم‌بینا یا رنگ‌ناشناس قابل استفاده است؟",
                "How do you make sure an interface works for people with low vision or colour blindness?",
                "چه ابزاری یا قاعده‌ای را به‌کار می‌بری؟",
                "Which tool or rule do you use?",
            ),
            Q(
                "process",
                "situational",
                "مهلت کم است و هم باید سریع طراحی کنی هم کیفیت را نگه داری. چه چیزی را ساده می‌کنی؟",
                "The deadline is short and you must design fast without losing quality. What do you simplify?",
                "چه چیزی را هرگز کنار نمی‌گذاری؟",
                "What would you never drop?",
            ),
        ),
    ),
    RoleDef(
        "data_analyst",
        "mixed",
        "تحلیلگر داده",
        "Data Analyst",
        "SQL، تفسیر داده و توضیح نتیجه",
        "SQL, interpreting data and explaining results",
        (
            C(
                "technical",
                "مهارت فنی داده",
                "Technical data skills",
                "SQL و مفاهیم آماری را درست توضیح می‌دهد",
                "explains SQL and statistical ideas correctly",
            ),
            C(
                "insight",
                "استخراج بینش",
                "Finding insight",
                "از داده به پیشنهاد عملی می‌رسد",
                "gets from data to an actionable recommendation",
            ),
            C(
                "quality",
                "کیفیت داده",
                "Data quality",
                "داده‌ی ناقص یا تکراری را پیدا می‌کند و گزارش می‌دهد",
                "finds and reports missing or duplicated data",
            ),
            C(
                "storytelling",
                "روایت نتیجه",
                "Communicating results",
                "نتیجه را برای مدیر ساده و دقیق می‌گوید",
                "tells a manager the result simply and accurately",
            ),
        ),
        (
            Q(
                "technical",
                "technical",
                "تفاوت INNER JOIN و LEFT JOIN را با یک مثال بگو. کی LEFT JOIN نتیجه‌ی اشتباه می‌دهد؟",
                "Explain INNER JOIN versus LEFT JOIN with an example. When does a LEFT JOIN give a misleading result?",
                "چطور شمارش تکراری را پیدا می‌کنی؟",
                "How do you spot double counting?",
            ),
            Q(
                "insight",
                "behavioral",
                "تحلیلی را بگو که به تصمیمی در شرکت انجامید.",
                "Tell me about an analysis that led to a decision at work.",
                "چه کسی تصمیم گرفت و چه شد؟",
                "Who decided, and what happened?",
            ),
            Q(
                "quality",
                "behavioral",
                "وقتی فهمیدی داده‌ها غلط‌اند چه کردی؟",
                "What did you do when you realised the data was wrong?",
                "به چه کسی خبر دادی؟",
                "Whom did you tell?",
            ),
            Q(
                "storytelling",
                "situational",
                "مدیر فقط ۵ دقیقه دارد. نتیجه‌ی یک تحلیل پیچیده را چطور ارائه می‌کنی؟",
                "A manager has only five minutes. How do you present the result of a complex analysis?",
                "چه چیزی را حذف می‌کنی؟",
                "What do you leave out?",
            ),
            Q(
                "insight",
                "technical",
                "نرخ تبدیل یک صفحه از ۳٪ به ۲٫۵٪ رسیده. چه بررسی‌هایی می‌کنی؟",
                "A page's conversion fell from 3% to 2.5%. What do you check?",
                "کدام فرضیه را اول آزمایش می‌کنی؟",
                "Which hypothesis do you test first?",
            ),
        ),
    ),
    RoleDef(
        "hr_specialist",
        "behavioral",
        "کارشناس منابع انسانی",
        "HR Specialist",
        "جذب، مصاحبه‌ی ساختاریافته و برخورد منصفانه",
        "Recruiting, structured interviews and fair treatment",
        (
            C(
                "recruiting",
                "جذب و ارزیابی",
                "Recruiting and assessment",
                "معیار روشن دارد و همه را یکسان ارزیابی می‌کند",
                "uses clear criteria and assesses everyone the same way",
            ),
            C(
                "fairness",
                "انصاف و رازداری",
                "Fairness and confidentiality",
                "تعصب را می‌شناسد و اطلاعات را محرمانه نگه می‌دارد",
                "recognises bias and keeps information confidential",
            ),
            C(
                "conflict",
                "حل اختلاف",
                "Resolving conflict",
                "گوش می‌دهد و راه‌حل منصفانه پیدا می‌کند",
                "listens and finds a fair solution",
            ),
            C(
                "communication",
                "ارتباط با افراد",
                "Communicating with people",
                "پیام‌های دشوار را محترمانه می‌گوید",
                "delivers difficult messages respectfully",
            ),
        ),
        (
            Q(
                "recruiting",
                "behavioral",
                "از جذبی بگو که معیار ارزیابی روشن داشتی. چطور ساختی‌اش؟",
                "Tell me about a hire where you had clear assessment criteria. How did you build them?",
                "چطور مطمئن شدی همه یکسان سنجیده شدند؟",
                "How did you make sure everyone was assessed the same way?",
            ),
            Q(
                "fairness",
                "situational",
                "مدیر می‌خواهد کسی را فقط به‌خاطر «حس خوبی که دارد» استخدام کند. چه می‌گویی؟",
                'A manager wants to hire someone just because of "a good feeling". What do you say?',
                "چه شواهدی می‌خواهی؟",
                "What evidence would you ask for?",
            ),
            Q(
                "conflict",
                "behavioral",
                "اختلافی بین دو همکار را حل کرده‌ای؟ چطور؟",
                "Have you resolved a conflict between two colleagues? How?",
                "طرف‌ها را جداگانه شنیدی؟",
                "Did you hear each side separately?",
            ),
            Q(
                "communication",
                "behavioral",
                "خبر ناخوشایندی را به کاندید یا کارمند دادی؟ چطور گفتی؟",
                "Did you ever give bad news to a candidate or an employee? How did you say it?",
                "چه چیزی را عوض می‌کردی؟",
                "What would you change?",
            ),
            Q(
                "fairness",
                "behavioral",
                "وقتی اطلاعات محرمانه‌ای در اختیارت بود و کسی پرسید، چه کردی؟",
                "What did you do when you held confidential information and someone asked about it?",
                "چه مرزی گذاشتی؟",
                "What boundary did you set?",
            ),
        ),
    ),
    RoleDef(
        "marketing",
        "behavioral",
        "کارشناس بازاریابی",
        "Marketing Specialist",
        "کمپین، سنجش نتیجه و بودجه‌ی محدود",
        "Campaigns, measuring results and small budgets",
        (
            C(
                "campaigns",
                "برنامه‌ریزی کمپین",
                "Campaign planning",
                "هدف، مخاطب و پیام روشن دارد",
                "has a clear goal, audience and message",
            ),
            C(
                "analytics",
                "سنجش و بهینه‌سازی",
                "Measurement and optimisation",
                "عدد می‌گیرد و بر اساس آن تصمیم می‌گیرد",
                "gathers numbers and decides on them",
            ),
            C(
                "creativity",
                "خلاقیت با منابع محدود",
                "Creativity on a budget",
                "با بودجه‌ی کم ایده‌ی اجرایی می‌سازد",
                "builds workable ideas on a small budget",
            ),
            C(
                "collaboration",
                "همکاری با تیم",
                "Working with the team",
                "با طراح، فروش و محصول هماهنگ می‌شود",
                "coordinates with design, sales and product",
            ),
        ),
        (
            Q(
                "campaigns",
                "behavioral",
                "از کمپینی بگو که خودت برنامه‌اش را ریختی. هدف و نتیجه چه بود؟",
                "Tell me about a campaign you planned. What was the goal and the result?",
                "مخاطب هدف دقیقاً چه کسانی بودند؟",
                "Who exactly was the target audience?",
            ),
            Q(
                "analytics",
                "behavioral",
                "وقتی عددها نشان داد کمپین کار نمی‌کند چه کردی؟",
                "What did you do when the numbers showed a campaign was not working?",
                "چه چیزی را متوقف کردی؟",
                "What did you stop?",
            ),
            Q(
                "creativity",
                "situational",
                "بودجه‌ی تو ۱۰ میلیون تومان است و باید یک محصول تازه را معرفی کنی. چه می‌کنی؟",
                "You have a small budget and must launch a new product. What do you do?",
                "اولین هفته چه می‌کنی؟",
                "What do you do in the first week?",
            ),
            Q(
                "collaboration",
                "behavioral",
                "با تیم فروش برای یک کمپین هماهنگ شدی؟ چه مشکلی پیش آمد؟",
                "Did you coordinate a campaign with the sales team? What went wrong?",
                "چطور حلش کردید؟",
                "How did you fix it?",
            ),
            Q(
                "analytics",
                "technical",
                "فرق نرخ کلیک، نرخ تبدیل و هزینه‌ی جذب مشتری را بگو و بگو کدام را برای تصمیم بودجه می‌بینی.",
                "Explain click rate, conversion rate and customer acquisition cost, and which you use for a budget decision.",
                "کدام شاخص گمراه‌کننده است؟",
                "Which metric can mislead?",
            ),
        ),
    ),
    RoleDef(
        "general",
        "behavioral",
        "مصاحبه‌ی رفتاری عمومی",
        "General Behavioural Interview",
        "برای دانشجو، تازه‌کار یا هر نقش: کار تیمی، مسئولیت و یادگیری",
        "For students, newcomers or any role: teamwork, ownership and learning",
        (
            C(
                "teamwork",
                "کار تیمی",
                "Teamwork",
                "نقش خود را در تیم روشن می‌گوید و به دیگران کمک می‌کند",
                "states their own role in the team and helps others",
            ),
            C(
                "ownership",
                "مسئولیت‌پذیری",
                "Ownership",
                "کار را تا نتیجه پیش می‌برد",
                "carries work through to a result",
            ),
            C(
                "learning",
                "یادگیری و بازخورد",
                "Learning and feedback",
                "از اشتباه و بازخورد درس می‌گیرد",
                "learns from mistakes and feedback",
            ),
            C(
                "communication",
                "ارتباط",
                "Communication",
                "روشن و محترمانه ارتباط می‌گیرد",
                "communicates clearly and respectfully",
            ),
        ),
        (
            Q(
                "teamwork",
                "behavioral",
                "از کار تیمی‌ای بگو که به آن افتخار می‌کنی. نقش خودت چه بود؟",
                "Tell me about a team project you are proud of. What was your own role?",
                "سخت‌ترین بخش چه بود؟",
                "What was the hardest part?",
            ),
            Q(
                "ownership",
                "behavioral",
                "از موقعیتی بگو که مسئولیتی را بدون اینکه کسی بخواهد به عهده گرفتی.",
                "Tell me about a time you took responsibility without being asked.",
                "چرا شروع کردی؟",
                "Why did you start?",
            ),
            Q(
                "learning",
                "behavioral",
                "آخرین بازخورد منفی که گرفتی چه بود و چه کردی؟",
                "What was the last piece of critical feedback you got, and what did you do with it?",
                "چه چیزی تغییر کرد؟",
                "What changed?",
            ),
            Q(
                "communication",
                "situational",
                "باید چیزی را به کسی توضیح دهی که زمینه‌اش را ندارد. چطور شروع می‌کنی؟",
                "You must explain something to someone with no background. How do you start?",
                "چطور می‌فهمی فهمیده است؟",
                "How do you know they understood?",
            ),
            Q(
                "teamwork",
                "situational",
                "همکارت سهمش را انجام نداده و مهلت نزدیک است. چه می‌کنی؟",
                "A teammate has not done their part and the deadline is close. What do you do?",
                "اول با چه کسی صحبت می‌کنی؟",
                "Whom do you talk to first?",
            ),
        ),
    ),
)

GENERIC_PROBES: tuple[tuple[str, str, str], ...] = (
    (
        "p_gen_role",
        "نقش خودت دقیقاً چه بود؟ کدام بخش را خودت انجام دادی؟",
        "What exactly was your own role? Which part did you do yourself?",
    ),
    (
        "p_gen_result",
        "نتیجه چه شد؟ اگر عددی دارد بگو.",
        "What was the result? Give a number if you have one.",
    ),
    (
        "p_gen_learn",
        "از این تجربه چه چیزی یاد گرفتی یا اگر دوباره بود چه می‌کردی؟",
        "What did you learn, or what would you do differently next time?",
    ),
)

# generic anchors (level → fa, en); the competency's focus is appended to levels 3 and 4
LEVELS_BEHAVIORAL: dict[int, tuple[str, str]] = {
    1: (
        "پاسخ کلی است و مثال مشخصی از تجربه‌ی خود نمی‌دهد.",
        "Answers in generalities and gives no specific example from their own experience.",
    ),
    2: (
        "مثالی می‌آورد، اما نقش خودش، اقدام مشخص یا نتیجه مبهم می‌ماند.",
        "Gives an example, but their own role, the concrete action or the outcome stays vague.",
    ),
    3: (
        "مثال مشخصی با نقش خود، اقدام‌های گام‌به‌گام و نتیجه‌ی روشن می‌آورد",
        "Gives a specific example with their own role, the steps taken and a clear outcome",
    ),
    4: (
        "علاوه بر ساختار کامل، نتیجه را اندازه می‌گیرد، از آن درس می‌گیرد و نشان می‌دهد در موقعیت تازه هم به‌کار می‌بندد",
        "On top of a full structure, measures the outcome, draws a lesson and shows how they apply it in a new situation",
    ),
}
LEVELS_TECHNICAL: dict[int, tuple[str, str]] = {
    1: (
        "مفهوم را اشتباه یا ناقص می‌گوید و مثالی نمی‌آورد.",
        "States the concept wrongly or incompletely and gives no example.",
    ),
    2: (
        "مفهوم اصلی را می‌داند اما جزئیات، مبادله‌ها یا مثال را نمی‌گوید.",
        "Knows the main concept but not the details, trade-offs or an example.",
    ),
    3: (
        "مفهوم را درست، با مثال و دلیل انتخاب توضیح می‌دهد",
        "Explains the concept correctly with an example and the reason for a choice",
    ),
    4: (
        "علاوه بر توضیح درست، مبادله‌ها و موارد مرزی را می‌شناسد و تصمیم را با شرایط مسئله وصل می‌کند",
        "Besides a correct explanation, knows the trade-offs and edge cases and ties the decision to the problem's conditions",
    ),
}
