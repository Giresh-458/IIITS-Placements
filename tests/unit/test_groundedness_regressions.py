"""Groundedness regressions taken from live crawl findings (2026-11-20).

Each case reproduces a real page structure that previously produced a false
positive or false negative. Expected values are taken from the live page text.
"""

from src.extraction.event_extractor import extract_candidates_from_pages, extract_from_text
from src.normalization.branch_normalizer import normalize_branch


def _page(html, text, url, institution):
    return {
        "url": url,
        "seed_url": url,
        "institution": institution,
        "html": html,
        "text": text,
        "depth": 1,
    }


def test_aaa_narrative_department_list_becomes_branches():
    text = (
        "Campus Recruitment Drive\nby\nInnowell Groups Pvt. Ltd., Sivakasi\n, on\n"
        "11 November 2026 (Wednesday)\nfor final-year students of the\n"
        "Artificial Intelligence and Data Science (AI&DS), Computer Science and "
        "Engineering (CSE), Cyber Security, Civil Engineering, Electronics and "
        "Communication Engineering (ECE), Electrical and Electronics Engineering "
        "(EEE), Information Technology (IT), and Mechanical Engineering\n"
        "departments."
    )

    result = extract_from_text(text, "https://aaaenggcoll.ac.in/event")

    assert result["company_candidate"].startswith("Innowell Groups Pvt. Ltd")
    assert set(result["branch_candidates"]) == {
        "AI_DS",
        "CSE",
        "CYBERSECURITY",
        "CIVIL",
        "ECE",
        "EEE",
        "IT",
        "MECH",
    }


def test_virtual_is_not_part_of_prime_vector_company_name():
    text = (
        "From Campus to Career: Prime Vector Virtual Recruitment Drive on 06-10-2026\n"
        "AAA College of Engineering and Technology\nsuccessfully conducted a\n"
        "Virtual Campus Recruitment Drive\nby\nPrime Vector, Hosur\n, on\n"
        "06 October 2026 (Tuesday)"
    )

    result = extract_from_text(text, "https://aaaenggcoll.ac.in/event")

    assert result["company_candidate"] == "Prime Vector"


def test_repeated_detail_page_title_is_not_treated_as_an_archive():
    html = """
    <html><body>
      <h1>Campus Drive by Vespar Media LLP</h1>
      <h2>Campus Drive by Vespar Media LLP</h2>
      <h3>Location: GIET Campus, Bhubaneswar</h3>
      <p>Vespar Media LLP conducted a Campus Selection Drive at GIET Autonomous.</p>
      <a href="https://giet.edu.in/event/campus-drive-by-techrays-labs-pvt-ltd/">Read More</a>
      <a href="https://giet.edu.in/event/campus-drive-by-vespar-media-llp/">Read More</a>
    </body></html>
    """
    url = "https://giet.edu.in/event/campus-drive-by-vespar-media-llp"
    text = "Campus Drive by Vespar Media LLP Location: GIET Campus, Bhubaneswar"
    page = _page(html, text, url, "GIET")

    candidates = extract_candidates_from_pages([page])

    assert len(candidates) == 1
    assert candidates[0].company_name == "Vespar Media LLP"


def test_notice_page_title_supplies_company_name():
    html = """
    <html><body>
      <h1>Besant Technologies Campus Drive</h1>
      <p>NOTICE</p>
      <p>Besant Technologies Campus Drive</p>
    </body></html>
    """
    url = "https://giet.edu.in/notice/besant-technologies-campus-drive-2"
    page = _page(html, html, url, "GIET Archive")

    candidates = extract_candidates_from_pages([page])

    assert len(candidates) == 1
    assert candidates[0].company_name == "Besant Technologies"


def test_inline_accordion_feed_emits_one_candidate_per_notice():
    html = """
    <html><body><div id="accordion">
      <a class="card-link" data-toggle="collapse" href="#c1">
        19, Nov 2026: T&P-096: CAMPUS RECRUITMENT – MINTO.AI - Registrations -Reg.
      </a>
      <div id="c1" class="collapse"><div class="card-body">
        CAMPUS RECRUITMENT – MINTO.AI
        The Training &amp; Placement Office invites applications for the recruitment drive by
        Minto.ai.
        Designation:
        Graduate Engineer Trainee
        CTC:
        ₹3.60 LPA
        Eligible Branches:
        Mechanical Engineering
        Electronics &amp; Communication Engineering
        Minimum CGPA:
        6.5
      </div></div>
      <a class="card-link" data-toggle="collapse" href="#c2">
        19, Nov 2026: T&amp;P-95: CAMPUS RECRUITMENT – BUTTERFLY EDUFIELDS PVT. LTD.
      </a>
      <div id="c2" class="collapse"><div class="card-body">
        CAMPUS RECRUITMENT – BUTTERFLY EDUFIELDS PVT. LTD.
        The Training &amp; Placement Office invites registrations for the internship
        opportunity offered by Butterfly Edufields Pvt. Ltd.
        Branches:
        Electronics &amp; Communication Engineering (ECE) and Mechanical Engineering
        Minimum CGPA:
        7.0
      </div></div>
      <a class="card-link" data-toggle="collapse" href="#c3">
        12, Nov 2026: T&amp;P-087: EPAM – Online Assessment | Schedule - Reg.
      </a>
      <div id="c3" class="collapse"><div class="card-body">
        EPAM – Online Assessment | 12 November 2026
        The shortlisted candidates for the EPAM Campus Recruitment Process are informed
        that the online assessment is scheduled for today.
        Date:
        12 November 2026
      </div></div>
    </div></body></html>
    """
    url = "https://hub.rgukt.ac.in/hub/tnp/index/0"
    page = _page(html, html, url, "RGUKT Basar")

    candidates = extract_candidates_from_pages([page])

    companies = {candidate.company_name.rstrip(".") for candidate in candidates}
    assert companies == {"MINTO.AI", "BUTTERFLY EDUFIELDS PVT. LTD", "EPAM"}
    minto = next(c for c in candidates if c.company_name.startswith("MINTO.AI"))
    assert {"MECH", "ECE"} <= set(minto.eligible_branches)


def test_social_navigation_is_not_extracted_as_a_company():
    html = """
    <html><body>
      <p>Facebook X Twitter LinkedIn Instagram Whatsapp Youtube</p>
      <h1>Campus drive for B-Tech students of batch 2026-2027</h1>
      <p>NOTICE</p>
      <p>Campus drive for B-Tech students of batch 2026-2027</p>
    </body></html>
    """
    url = "https://giet.edu.in/notice/campus-drive-for-b-tech-students-of-batch-2026-2027-4"
    page = _page(html, html, url, "GIET Archive")

    assert extract_candidates_from_pages([page]) == []


def test_singular_eligible_branch_label_is_parsed():
    text = (
        "Eligible Branch:\n"
        "B.Tech./B.E. – CSE\n"
        "Minimum CGPA:\n7.5 and above\n"
        "CTC:\n₹4.00–₹5.00 LPA"
    )

    result = extract_from_text(text, "https://example.edu/notice")

    assert result["branch_candidates"] == ["CSE"]
    assert "4.00" in result["ctc_candidate"]
    assert "5.00" in result["ctc_candidate"]


def test_mechanical_civil_and_chemical_branches_survive_normalization():
    normalized = normalize_branch(["MECH", "CIVIL", "CHEMICAL"])

    assert set(normalized) == {"MECH", "CIVIL", "CHEMICAL"}


def test_sidebar_none_layout_wrapper_does_not_delete_the_article():
    html = """
    <html><body>
      <div class="sidebar-none sidebar-divider-off">
        <h1 class="entry-title">Campus Placement Drive by Alpha Corp</h1>
        <article>
          <div class="entry-content">
            Campus Recruitment Drive by Alpha Corp.
            Eligible Branches: CSE.
            CTC: 12 LPA.
          </div>
        </article>
      </div>
    </body></html>
    """
    page = _page(
        html,
        html,
        "https://adgips.example/placement-notice/alpha-corp",
        "ADGIPS",
    )

    candidates = extract_candidates_from_pages([page])

    assert len(candidates) == 1
    assert candidates[0].company_name.startswith("Alpha Corp")
    assert candidates[0].eligible_branches == ["CSE"]


def test_ctc_range_is_preserved_and_normalizes_to_the_minimum():
    from src.normalization.compensation_normalizer import normalize_compensation

    result = extract_from_text("CTC:\n₹5.00 – ₹10.00 LPA", "https://example.edu/notice")

    assert "5.00" in result["ctc_candidate"]
    assert "10.00" in result["ctc_candidate"]
    amount, _, unit, _, _ = normalize_compensation(
        result["ctc_candidate"], result["ctc_candidate"]
    )
    assert amount == 5.0
    assert unit == "LPA"


def test_prose_word_branches_does_not_hide_the_labeled_branch_list():
    text = (
        "Interested and eligible students from the ECE and EEE branches are advised "
        "to review the details carefully.\n"
        "• Eligible Branches: ECE and EEE\n"
        "• Eligible Batch: 2027 graduating batch only\n"
        "• Potential PPO: Yes, with a stated CTC of ₹3.00 LPA."
    )

    result = extract_from_text(text, "https://example.edu/notice")

    assert {"ECE", "EEE"} <= set(result["branch_candidates"])


def test_all_branches_phrase_is_still_recognized_without_a_colon():
    text = (
        "Learning Routes Campus Placement Drive – B.Tech(All Branches), "
        "BBA & MBA - 2027 Batch"
    )

    result = extract_from_text(text, "https://example.edu/notice")

    assert "ALL_BRANCHES" in result["branch_candidates"]
    assert "MBA" in result["branch_candidates"]


def test_rgukt_notice_board_parses_inline_recruitment_notice():
    from src.extraction.event_extractor import extract_candidates_from_pages

    html = """
    <html><body>
      <div class="notice-item" id="notice-flowserve">
        <h2>30 Nov 2026, 10:36 AM NEW T&P/99: Campus Recruitment Notification – Flowserve | AY 2026–27</h2>
        <div class="notice-body">
          <h3>Campus Recruitment Notification – Flowserve</h3>
          <p>Company: Flowserve Website: https://www.flowserve.com / Position: Field Service Representative</p>
          <p>Job Location: Baroda, Gujarat Eligible Branches: ECE, Mechanical Engineering and Electrical Engineering</p>
          <p>Approximate CTC: ₹4.5 LPA Stipend: ₹30,000 per month</p>
        </div>
      </div>
      <div class="notice-item" id="notice-thermax">
        <h2>01 Dec 2026 T&P/100: Thermax – Innomax 2026 - National Innovation Challenge</h2>
        <div class="notice-body">Innovation challenge for students.</div>
      </div>
    </body></html>
    """
    pages = [
        {
            "url": "https://hub.rgukt.ac.in/hub/notice/index",
            "html": html,
            "text": "",
            "institution": "RGUKT Basar",
            "seed_url": "https://hub.rgukt.ac.in/hub/notice/index",
        }
    ]

    candidates = extract_candidates_from_pages(pages)

    assert len(candidates) == 1
    candidate = candidates[0]
    assert candidate.company_name == "Flowserve"
    assert candidate.role == "Field Service Representative"
    assert {"ECE", "MECH", "EEE"} <= set(candidate.eligible_branches)
    assert candidate.ctc_raw == "₹4.5 LPA"
    assert candidate.event_date_raw == "30 Nov 2026"
