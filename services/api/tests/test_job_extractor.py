from app.services.job_extractor import extract_job_from_html_or_text, parse_company_and_title


PAYLOCITY_HTML = """
<html><head>
  <meta property="og:title" content="Medecision Inc. - Forward Deployed AI Engineer" />
  <title>Medecision Inc. - Forward Deployed AI Engineer</title>
</head><body>
  <h2 id="LayoutLogoName">Medecision Inc.</h2>
  <div class="job-preview" role="main">
    <span class="job-preview-title left"><span>Forward Deployed AI Engineer</span></span>
    <div class="job-preview-details">
      <div class="job-listing-header">Description</div>
      <div><p>We're looking for a Forward Deployed AI Engineer at Medecision.</p></div>
      <div class="job-listing-header">Requirements</div>
      <div><p>Serve as the technical owner for customer AI deployments.</p></div>
      <div class="job-listing-header">Salary Description</div>
      <div>$140,000 - $165,000</div>
    </div>
    <div class="preview-bottom-apply-btn"><a>Apply</a></div>
  </div>
  <script>window.pageData = {"jobTitle":"Forward Deployed AI Engineer","moduleName":"Medecision Inc.","showSocialWidget":true};</script>
</body></html>
"""


def test_recruiting_brand_is_not_used_as_company_name():
    extracted = extract_job_from_html_or_text(
        url="https://ats.rippling.com/shipium/jobs/1944d584-7084-4e3a-9bfb-74d83c62a46c",
        raw_text="Shipium\nSenior Data Scientist\nBuild forecasting models for logistics customers.",
        page_title="Senior Data Scientist at Shipium",
    )
    assert extracted["company_name"] == "Shipium"
    assert extracted["original_title"] == "Senior Data Scientist"


def test_parse_company_and_title_from_paylocity_page_title():
    company, title = parse_company_and_title("Medecision Inc. - Forward Deployed AI Engineer")
    assert company == "Medecision Inc."
    assert title == "Forward Deployed AI Engineer"


def test_paylocity_html_extracts_employer_role_and_description():
    extracted = extract_job_from_html_or_text(
        url="https://recruiting.paylocity.com/Recruiting/Jobs/Details/4590403",
        raw_html=PAYLOCITY_HTML,
        page_title="Medecision Inc. - Forward Deployed AI Engineer",
    )
    assert extracted["source_platform"] == "paylocity"
    assert extracted["company_name"] == "Medecision Inc."
    assert extracted["original_title"] == "Forward Deployed AI Engineer"
    assert "technical owner for customer AI deployments" in extracted["cleaned_description"]
    assert extracted["salary_range"] == "$140,000 - $165,000"


def test_coinbase_compensation_and_work_environment_are_extracted_independently():
    extracted = extract_job_from_html_or_text(
        url="https://www.coinbase.com/careers/positions/8072932?gh_jid=8072932",
        raw_text="""
        Forward Deployed Engineer, Finance [Office of the CTO]
        Remote - USA Job ID#: P77680
        Ready to do the most impactful work of your career?
        Coinbase is a remote-first, but not remote-only company.
        Annual base salary range (excluding equity and bonus):
        $218,025—$256,500 USD
        """,
        page_title="Forward Deployed Engineer, Finance [Office of the CTO], Remote - USA - Coinbase",
    )
    assert extracted["salary_range"] == "$218,025—$256,500 USD"
    assert extracted["work_mode"] == "remote"
    assert extracted["location"] == "USA"


def test_pasted_jd_header_keeps_company_and_role_separate():
    extracted = extract_job_from_html_or_text(
        raw_text="""
        Coinbase
        Forward Deployed Engineer, Finance [Office of the CTO]
        Remote - USA Job ID#: P77680
        Annual base salary range (excluding equity and bonus):
        $218,025—$256,500 USD
        """,
        page_title="Coinbase",
    )
    assert extracted["company_name"] == "Coinbase"
    assert extracted["original_title"] == "Forward Deployed Engineer, Finance [Office of the CTO]"
    assert extracted["salary_range"] == "$218,025—$256,500 USD"
    assert extracted["work_mode"] == "remote"
    assert extracted["location"] == "USA"


def test_hybrid_work_setup_is_not_overridden_by_remote_collaboration_language():
    extracted = extract_job_from_html_or_text(
        raw_text="Hybrid - Austin, TX\nCollaborate with remote teammates across the platform organization.",
        page_title="Staff Platform Engineer",
    )
    assert extracted["work_mode"] == "hybrid"
    assert extracted["location"] == "Austin, TX"


def test_json_ld_description_ignores_career_page_chrome():
    extracted = extract_job_from_html_or_text(
        url="https://www.coinbase.com/careers/positions/8072932",
        raw_html="""
        <html><head>
          <script type="application/ld+json">
            {
              "@type": "JobPosting",
              "title": "Forward Deployed Engineer, Finance",
              "hiringOrganization": {"name": "Coinbase"},
              "description": "<p>Ready to do the most impactful work of your career? Coinbase is building the future of finance for people and institutions worldwide.</p><p>Embed with FP&A leadership to surface automation opportunities across treasury workflows.</p>"
            }
          </script>
        </head><body>
          <div>Skip to content</div>
          <div>Sign in</div>
          <p>Ready to do the most impactful work of your career? Coinbase is building the future of finance for people and institutions worldwide.</p>
          <div>Cookie consent manager</div>
          <p>When you visit our website, we may store cookies on your browser for your security.</p>
        </body></html>
        """,
        page_title="Forward Deployed Engineer, Finance - Coinbase",
    )
    assert extracted["extraction_method"] == "json_ld"
    assert extracted["company_name"] == "Coinbase"
    assert "future of finance" in extracted["cleaned_description"]
    assert "Skip to content" not in extracted["cleaned_description"]
    assert "Cookie consent manager" not in extracted["cleaned_description"]
    assert "Sign in" not in extracted["cleaned_description"]


def test_adp_page_text_uses_employer_name_and_drops_career_center_chrome():
    extracted = extract_job_from_html_or_text(
        url="https://workforcenow.adp.com/mascsr/default/mdf/recruitment/recruitment.html?cid=test&jobId=600348",
        raw_text="""
        FacebookLinkedInEmailXCopy URL
        If you are unable to complete this application due to a disability, contact this employer to ask for an accommodation or an alternative application process.
        AI Automation Engineer
        Remote, CA
        TodayRequisition ID: 1102
        Salary Range: CA$120,000.00 To CA$130,000.00 Annually
        Role summary
        You will build the AI automations and agents that remove manual work across the company’s business units.
        Responsibilities
        Map roles and tasks in each business unit and score each task for automation potential.
        About Parallels
        Parallels is a top VDI/EUC product helping businesses since 1999.
        #LI-Remote
        BackApply
        Copyright © 2026, ADP, Inc. All rights reserved.
        Powered by
        """,
        page_title="Career Center | Recruitment",
    )
    assert extracted["source_platform"] == "adp"
    assert extracted["company_name"] == "Parallels"
    assert extracted["original_title"] == "AI Automation Engineer"
    assert "CA$120,000.00" in (extracted["salary_range"] or "")
    assert "CA$130,000.00" in (extracted["salary_range"] or "")
    assert extracted["cleaned_description"].startswith("Role summary")
    assert "score each task for automation potential" in extracted["cleaned_description"]
    assert "Facebook" not in extracted["cleaned_description"]
    assert "unable to complete this application due to a disability" not in extracted["cleaned_description"]
    assert "BackApply" not in extracted["cleaned_description"]
    assert "Copyright" not in extracted["cleaned_description"]
    assert "#LI-Remote" not in extracted["cleaned_description"]
    assert extracted["company_name"] != "Workforcenow"


def test_adp_description_uses_stated_employer_instead_of_logo_filename():
    extracted = extract_job_from_html_or_text(
        url="https://workforcenow.adp.com/mascsr/default/mdf/recruitment/recruitment.html?cid=750c862e-b802-49e4-952d-5049b07cf887&jobId=960538",
        raw_text="""
        Machine Learning Engineer
        Remote, US
        Information Technology Strategies, Inc. is a government IT solutions provider servicing commercial and government initiative in various parts of the United States. We are currently seeking a Machine Learning Engineer to work for our company.
        Summary:
        Client Agency is the Transportation Security Administration (TSA).
        Work With Us IT-Strat is a technology consulting company.
        """,
        page_title="Career Center | Recruitment",
    )
    assert extracted["company_name"] == "Information Technology Strategies, Inc."
    assert extracted["original_title"] == "Machine Learning Engineer"
    assert extracted["company_name"] != "Rgb"


def test_selected_exact_jd_text_drops_cookie_and_nav_chrome():
    extracted = extract_job_from_html_or_text(
        raw_text="""
        Skip to content
        Sign in
        Back to jobs
        Ready to do the most impactful work of your career? Coinbase is building the future of finance for people and institutions worldwide.
        Embed with FP&A leadership to surface automation opportunities across treasury workflows.
        Cookie consent manager
        When you visit our website, we may store cookies on your browser for your security.
        """,
        page_title="Forward Deployed Engineer, Finance",
    )
    assert "future of finance" in extracted["cleaned_description"]
    assert "Embed with FP&A leadership" in extracted["cleaned_description"]
    assert "Skip to content" not in extracted["cleaned_description"]
    assert "Cookie consent manager" not in extracted["cleaned_description"]
