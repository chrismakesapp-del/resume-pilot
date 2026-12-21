import { describe, expect, it } from "vitest";
import { extractJobFromPage, selectJobAdapter } from "../src/adapters/registry";
import {
  companyFromAssetName,
  companyFromCareerCenterBranding,
  parseJobHeaderFromDescription,
} from "../src/adapters/utils";

function makeDoc(html: string): Document {
  return new DOMParser().parseFromString(html, "text/html");
}

describe("Job Description Extraction Engine & Site Adapters", () => {
  it("extracts JSON-LD JobPosting with high confidence and strips tracking params", async () => {
    const doc = makeDoc(`
      <html><head>
        <script type="application/ld+json">
          {
            "@type": "JobPosting",
            "title": "Senior Backend Engineer - Remote",
            "hiringOrganization": { "@type": "Organization", "name": "Helios Systems" },
            "jobLocationType": "TELECOMMUTE",
            "identifier": { "value": "GH-5510" },
            "description": "<p>Build distributed Python and FastAPI microservices. Salary $180,000 - $210,000.</p>"
          }
        </script>
      </head><body><main><h1>Senior Backend Engineer</h1></main></body></html>
    `);

    const job = await extractJobFromPage(
      doc,
      "https://boards.greenhouse.io/helios/jobs/5510?utm_source=linkedin&gh_src=abc"
    );

    expect(job.source_platform).toBe("greenhouse");
    expect(job.extraction_method).toBe("json_ld");
    expect(job.extraction_confidence).toBeGreaterThanOrEqual(0.95);
    expect(job.company_name).toBe("Helios Systems");
    expect(job.normalized_title).toBe("Senior Backend Engineer");
    expect(job.work_mode).toBe("remote");
    expect(job.canonical_url).toBe("https://boards.greenhouse.io/helios/jobs/5510");
    expect(job.content_hash).toBeTruthy();
  });

  it("matches all 8 dedicated platforms and generic career pages cleanly", () => {
    const doc = makeDoc("<html><body><main><h1>Engineer</h1></main></body></html>");
    expect(selectJobAdapter(new URL("https://www.linkedin.com/jobs/view/12345"), doc).platform).toBe("linkedin");
    expect(selectJobAdapter(new URL("https://boards.greenhouse.io/acme/jobs/12"), doc).platform).toBe("greenhouse");
    expect(selectJobAdapter(new URL("https://jobs.lever.co/acme/uuid-1"), doc).platform).toBe("lever");
    expect(selectJobAdapter(new URL("https://jobs.ashbyhq.com/acme/uuid-2"), doc).platform).toBe("ashby");
    expect(selectJobAdapter(new URL("https://acme.wd5.myworkdayjobs.com/en-US/Careers/job/123"), doc).platform).toBe("workday");
    expect(selectJobAdapter(new URL("https://jobs.smartrecruiters.com/Acme/74399"), doc).platform).toBe("smartrecruiters");
    expect(selectJobAdapter(new URL("https://www.indeed.com/viewjob?jk=abc123"), doc).platform).toBe("indeed");
    expect(selectJobAdapter(new URL("https://careers-acme.icims.com/jobs/999/job"), doc).platform).toBe("icims");
    expect(selectJobAdapter(new URL("https://recruiting.paylocity.com/Recruiting/Jobs/Details/4590403"), doc).platform).toBe("paylocity");
    expect(selectJobAdapter(new URL("https://www1.jobdiva.com/portal/?a=abc#/jobs/33753894"), doc).platform).toBe("jobdiva");
    expect(selectJobAdapter(new URL("https://careers.example.com/roles/staff-eng"), doc).platform).toBe("generic");
    expect(
      selectJobAdapter(
        new URL("https://workforcenow.adp.com/mascsr/default/mdf/recruitment/recruitment.html?cid=test&jobId=600348"),
        doc
      ).platform
    ).toBe("adp");
  });

  it("strips navigation, footer, and recommended jobs noise on generic career pages", async () => {
    const doc = makeDoc(`
      <html><body>
        <nav>Home | Careers | Sign In</nav>
        <main>
          <h1>Staff Platform Engineer</h1>
          <p>We are seeking a Staff Platform Engineer experienced with PostgreSQL, Redis, and AWS.</p>
          <div class="recommended-jobs">Recommended Jobs: Sales Rep</div>
        </main>
        <footer>Copyright 2026 Example Corp</footer>
      </body></html>
    `);

    const job = await extractJobFromPage(doc, "https://careers.example.com/roles/staff-platform");
    expect(job.cleaned_description).toContain("PostgreSQL, Redis, and AWS");
    expect(job.cleaned_description).not.toContain("Sign In");
    expect(job.cleaned_description).not.toContain("Copyright 2026");
    expect(job.cleaned_description).not.toContain("Sales Rep");
    expect(job.company_name).not.toBe("careers");
  });

  it("extracts Paylocity company, role, and description from page markup instead of the recruiting hostname", async () => {
    const doc = makeDoc(`
      <html><head>
        <meta property="og:title" content="Medecision Inc. - Forward Deployed AI Engineer" />
        <title>Medecision Inc. - Forward Deployed AI Engineer</title>
      </head><body>
        <h2 id="LayoutLogoName">Medecision Inc.</h2>
        <div class="job-preview" role="main">
          <a class="apply-button">Apply</a>
          <div class="job-preview-header">
            <span class="job-preview-title left"><span>Forward Deployed AI Engineer</span></span>
            <div class="preview-location">Fully Remote • Chicago, IL</div>
          </div>
          <div class="job-preview-details">
            <a class="apply-button">Apply</a>
            <div class="job-listing-header">Description</div>
            <div><p>We’re looking for our next bold leader – a Forward Deployed AI Engineer – to join our quest to provide market-transforming solutions for businesses, care teams and consumers to interactively manage health and care.</p><p>At Medecision, you’ll have the chance to work with people that have incredible intellect.</p></div>
            <div class="job-listing-header">Requirements</div>
            <div><p>What You’ll Do</p><ul><li>Serve as the technical owner for customer AI deployments.</li></ul></div>
            <div class="job-listing-header">Salary Description</div>
            <div>$140,000 - $165,000</div>
          </div>
          <a href="/Recruiting/Jobs/All/abc">View All Jobs</a>
        </div>
        <script>window.pageData = {"jobTitle":"Forward Deployed AI Engineer","moduleName":"Medecision Inc.","showSocialWidget":true};</script>
      </body></html>
    `);

    const job = await extractJobFromPage(
      doc,
      "https://recruiting.paylocity.com/Recruiting/Jobs/Details/4590403?jr_id=abc"
    );

    expect(job.source_platform).toBe("paylocity");
    expect(job.company_name).toBe("Medecision Inc.");
    expect(job.original_title).toBe("Forward Deployed AI Engineer");
    expect(job.cleaned_description).toContain("Forward Deployed AI Engineer");
    expect(job.cleaned_description).toMatch(/health and care\.\n+At Medecision/);
    expect(job.cleaned_description).toContain("technical owner for customer AI deployments");
    expect(job.cleaned_description).toContain("$140,000 - $165,000");
    expect(job.cleaned_description.toLowerCase()).not.toMatch(/^apply$/m);
    expect(job.cleaned_description).not.toContain("View All Jobs");
    expect(job.salary_range).toBe("$140,000 - $165,000");
    expect(job.work_mode).toBe("remote");
    expect(job.location).toBe("Chicago, IL");
  });

  it("extracts Coinbase compensation, remote setup, and work location as separate fields", async () => {
    const doc = makeDoc(`
      <html><head>
        <title>Forward Deployed Engineer, Finance [Office of the CTO], Remote - USA - Coinbase</title>
        <script type="application/ld+json">
          {
            "@type": "JobPosting",
            "title": "Forward Deployed Engineer, Finance [Office of the CTO]",
            "hiringOrganization": { "name": "Coinbase" },
            "description": "<p>Ready to do the most impactful work of your career?</p><p>Remote - USA Job ID#: P77680</p><p>Coinbase is a remote-first, but not remote-only company.</p><p>Annual base salary range (excluding equity and bonus):</p><p>$218,025—$256,500 USD</p>"
          }
        </script>
      </head><body>
        <h1>Forward Deployed Engineer, Finance [Office of the CTO]</h1>
        <div>Remote - USA Job ID#: P77680</div>
        <p>Annual base salary range (excluding equity and bonus):</p>
        <p>$218,025—$256,500 USD</p>
      </body></html>
    `);

    const job = await extractJobFromPage(doc, "https://www.coinbase.com/careers/positions/8072932?gh_jid=8072932");
    expect(job.company_name).toBe("Coinbase");
    expect(job.salary_range).toBe("$218,025—$256,500 USD");
    expect(job.work_mode).toBe("remote");
    expect(job.location).toBe("USA");
  });

  it("reads a company-first pasted header without swapping company and role", () => {
    expect(
      parseJobHeaderFromDescription(
        "Coinbase\nForward Deployed Engineer, Finance [Office of the CTO]\nRemote - USA"
      )
    ).toEqual({
      company: "Coinbase",
      title: "Forward Deployed Engineer, Finance [Office of the CTO]",
    });
  });

  it("treats a hybrid posting as hybrid even when the description mentions remote collaboration", async () => {
    const doc = makeDoc(`
      <html><body>
        <h1>Staff Platform Engineer</h1>
        <div class="location">Hybrid - Austin, TX</div>
        <main>
          <p>Collaborate with remote teammates across the platform organization and ship reliable services.</p>
        </main>
      </body></html>
    `);

    const job = await extractJobFromPage(doc, "https://careers.example.com/roles/staff-platform");
    expect(job.work_mode).toBe("hybrid");
    expect(job.location).toBe("Austin, TX");
  });

  it("does not treat Workday tenant slugs as the employer name when JSON-LD is missing", async () => {
    const doc = makeDoc(`
      <html><head>
        <meta property="og:title" content="Staff Forward Deployed AI Engineer" />
        <title>Staff Forward Deployed AI Engineer</title>
      </head><body>
        <h2 data-automation-id="jobPostingHeader">Staff Forward Deployed AI Engineer</h2>
        <div data-automation-id="jobPostingDescription">
          <p>Procore Technologies is hiring a Staff Forward Deployed AI Engineer.</p>
        </div>
      </body></html>
    `);

    const job = await extractJobFromPage(
      doc,
      "https://procore.wd12.myworkdayjobs.com/procore_external_careers/job/Staff-Forward-Deployed-AI-Engineer_R0019371"
    );

    expect(job.company_name).not.toBe("procore");
    expect(job.original_title).toBe("Staff Forward Deployed AI Engineer");
    expect(job.cleaned_description).toContain("Staff Forward Deployed AI Engineer");
  });

  it("reads JobPosting JSON-LD when @type is a schema.org URL or array", async () => {
    const doc = makeDoc(`
      <html><head>
        <script type="application/ld+json">
          {
            "@type": ["https://schema.org/JobPosting"],
            "title": "Platform Engineer",
            "hiringOrganization": { "name": "Northwind Labs" },
            "description": "<p>Build reliable data platforms for Northwind Labs customers.</p>"
          }
        </script>
      </head><body><main><h1>Platform Engineer</h1></main></body></html>
    `);

    const job = await extractJobFromPage(doc, "https://careers.northwind.example/jobs/platform");
    expect(job.company_name).toBe("Northwind Labs");
    expect(job.original_title).toBe("Platform Engineer");
  });

  it("extracts JobDiva company, role, and description without portal chrome or section headings", async () => {
    const doc = makeDoc(`
      <html><head><title>Candidate Portal</title></head><body>
        <div>Quick security check</div>
        <p>Please confirm you're human to continue. This only takes a moment.</p>
        <div>Create Job Alert</div>
        <div>Search Jobs Sign In Register With Us</div>
        <h1>THE ROLE</h1>
        <h2>Job Description</h2>
        <div>Senior/Staff Applied AI Engineer</div>
        <div>Enterprise AI Solutions</div>
        <div>Remote (United States) | Full-time</div>
        <h3>THE ROLE</h3>
        <p>As an Applied AI Engineer, you will take current generative AI and machine learning methods and turn them into working solutions for our clients.</p>
        <h3>WHAT YOU'LL DO</h3>
        <ul><li>Work with clients to take generative AI and ML projects from an early idea through to production.</li></ul>
        <div>EEO Form</div>
        <p>Our company is an equal opportunity employer.</p>
        <footer>Marathon TS is committed to the development of a creative, diverse and inclusive work environment.</footer>
      </body></html>
    `);

    const job = await extractJobFromPage(
      doc,
      "https://www1.jobdiva.com/portal/?a=abc#/jobs/33753894"
    );

    expect(job.source_platform).toBe("jobdiva");
    expect(job.company_name).toBe("Enterprise AI Solutions");
    expect(job.original_title).toBe("Senior/Staff Applied AI Engineer");
    expect(job.cleaned_description).toContain("Applied AI Engineer, you will take current generative AI");
    expect(job.cleaned_description).toContain("Work with clients to take generative AI and ML projects");
    expect(job.cleaned_description).not.toContain("Quick security check");
    expect(job.cleaned_description).not.toContain("EEO Form");
    expect(job.cleaned_description).not.toContain("Create Job Alert");
  });

  it("prefers the exact JSON-LD job description over noisy career-page chrome", async () => {
    const doc = makeDoc(`
      <html><head>
        <title>Forward Deployed Engineer, Finance - Coinbase</title>
        <script type="application/ld+json">
          {
            "@type": "JobPosting",
            "title": "Forward Deployed Engineer, Finance",
            "hiringOrganization": { "name": "Coinbase" },
            "description": "<p>Ready to do the most impactful work of your career? Coinbase is building the future of finance for people and institutions.</p><p>What you'll do:</p><ul><li>Embed with FP&A leadership to surface automation opportunities.</li></ul><p>Required Skills and Experience: 5+ years of software engineering experience shipping production systems.</p>"
          }
        </script>
      </head><body>
        <div>Skip to contentSkip to site index</div>
        <div>Earn up to $2,000 when you buy $50 in crypto</div>
        <div>Sign in</div>
        <div>Sign up</div>
        <main>
          <a>Back to jobs</a>
          <h1>Forward Deployed Engineer, Finance</h1>
          <p>Ready to do the most impactful work of your career? Coinbase is building the future of finance for people and institutions.</p>
          <p>What you'll do:</p>
          <ul><li>Embed with FP&A leadership to surface automation opportunities.</li></ul>
          <p>Required Skills and Experience: 5+ years of software engineering experience shipping production systems.</p>
        </main>
        <div>Cookie consent manager</div>
        <p>When you visit our website, we may store cookies on your browser for your security and to help us better understand user behavior.</p>
        <div>Your Privacy</div>
      </body></html>
    `);

    const job = await extractJobFromPage(doc, "https://www.coinbase.com/careers/positions/8072932?gh_jid=8072932");
    expect(job.extraction_method).toBe("json_ld");
    expect(job.company_name).toBe("Coinbase");
    expect(job.cleaned_description).toContain("Embed with FP&A leadership");
    expect(job.cleaned_description).toContain("5+ years of software engineering");
    expect(job.cleaned_description).not.toContain("Skip to content");
    expect(job.cleaned_description).not.toContain("Sign in");
    expect(job.cleaned_description).not.toContain("Cookie consent manager");
    expect(job.cleaned_description).not.toContain("Earn up to $2,000");
  });

  it("drops aggregator chrome and keeps the posted Jobright description", async () => {
    const doc = makeDoc(`
      <html><head>
        <title>Senior AI Ops Engineer @ Bixal | Jobright.ai</title>
        <script type="application/ld+json">
          {
            "@type": "JobPosting",
            "title": "Senior AI Ops Engineer",
            "hiringOrganization": { "name": "Bixal" },
            "description": "<p>Bixal is hiring a Senior AI Ops Engineer to design, develop, and implement AI-powered solutions for a large Databricks on AWS platform.</p><h3>Responsibilities</h3><ul><li>Lead the design and deployment of scalable AI/ML solutions that improve platform operations.</li></ul><h3>Benefits</h3><p>Flex hours and 401K with matching incentive for eligible employees.</p>"
          }
        </script>
      </head><body>
        <main>
          <div>Upgrade to Turbo: Get Hired Faster</div>
          <div>Apply with Autofill</div>
          <div>81% GOOD MATCH</div>
          <div>Insider Connection @Bixal</div>
          <h1>Senior AI Ops Engineer</h1>
          <p>Bixal is hiring a Senior AI Ops Engineer to design, develop, and implement AI-powered solutions for a large Databricks on AWS platform.</p>
          <h3>Responsibilities</h3>
          <ul><li>Lead the design and deployment of scalable AI/ML solutions that improve platform operations.</li></ul>
          <h2>Why this job is a match</h2>
          <p>Hopper is hiring a Staff Machine Learning Engineer for pricing models.</p>
          <div>ASK ORION</div>
          <div>Customize Your Resume</div>
        </main>
      </body></html>
    `);

    const job = await extractJobFromPage(doc, "https://jobright.ai/jobs/info/6b25a63c8adab3bec560b13a");
    expect(job.company_name).toBe("Bixal");
    expect(job.cleaned_description).toContain("Bixal is hiring a Senior AI Ops Engineer");
    expect(job.cleaned_description).toContain("scalable AI/ML solutions");
    expect(job.cleaned_description).not.toContain("Upgrade to Turbo");
    expect(job.cleaned_description).not.toContain("Insider Connection");
    expect(job.cleaned_description).not.toContain("Why this job is a match");
    expect(job.cleaned_description).not.toContain("Hopper is hiring");
    expect(job.cleaned_description).not.toContain("Customize Your Resume");
  });

  it("keeps a structured Workday description when JSON-LD is a single flattened block", async () => {
    const doc = makeDoc(`
      <html><head>
        <script type="application/ld+json">
          {
            "@type": "JobPosting",
            "title": "Senior AI Software Engineer",
            "hiringOrganization": { "name": "Data Innovations, LLC" },
            "description": "Data Innovations Senior AI Software Engineer designs software and AI-enabled solutions. Essential Functions include designing generative AI applications and following responsible AI practices across the product lifecycle."
          }
        </script>
      </head><body>
        <h2 data-automation-id="jobPostingHeader">Senior AI Software Engineer</h2>
        <div data-automation-id="jobPostingDescription">
          <p>Data Innovations Senior AI Software Engineer designs software and AI-enabled solutions.</p>
          <p>Essential Functions and Responsibilities</p>
          <ul><li>Design generative AI applications and follow responsible AI practices across the product lifecycle.</li></ul>
        </div>
      </body></html>
    `);

    const job = await extractJobFromPage(
      doc,
      "https://datainnovations.wd504.myworkdayjobs.com/en-US/DIcareers/job/Remote---USA/Senior-AI-Software-Engineer_JR100046-1"
    );
    expect(job.source_platform).toBe("workday");
    expect(job.cleaned_description).toContain("Essential Functions and Responsibilities");
    expect(job.cleaned_description).toMatch(/designs software and AI-enabled solutions\.\n+/);
  });

  it("reads the ADP employer and posted description instead of the Workforce Now hostname", async () => {
    const doc = makeDoc(`
      <html><head><title>Career Center | Recruitment</title></head><body>
        <img id="imgLogo" class="header-logo" alt="Company Logo" />
        <div class="job-description-main-container">
          <div class="job-description-share">Facebook LinkedIn Email X Copy URL</div>
          <sdf-alert class="job-description-vsid-info">If you are unable to complete this application due to a disability, contact this employer to ask for an accommodation or an alternative application process.</sdf-alert>
          <h2 class="job-description-title">AI Automation Engineer</h2>
          <div class="job-description-location">Remote, CA</div>
          <span class="job-description-requisition">Requisition ID: 1102</span>
          <button>Apply</button>
          <div class="job-description-salary-details">Salary Range: CA$120,000.00 To CA$130,000.00 Annually</div>
          <div class="job-description-data">
            <p>Role summary</p>
            <p>You will build the AI automations and agents that remove manual work across the company’s business units.</p>
            <h3>Responsibilities</h3>
            <ul><li>Map roles and tasks in each business unit and score each task for automation potential.</li></ul>
            <h3>Requirements</h3>
            <ul><li>5+ years in automation, process improvement, data or software engineering.</li></ul>
            <p>About Parallels</p>
            <p>Parallels is a top VDI/EUC product helping businesses since 1999.</p>
            <p>#LI-Remote</p>
          </div>
          <div class="job-description-snackbar">Back Apply</div>
          <div class="description-footer-container">Copyright © 2026, ADP, Inc. All rights reserved. Powered by Privacy Legal</div>
        </div>
      </body></html>
    `);

    const job = await extractJobFromPage(
      doc,
      "https://workforcenow.adp.com/mascsr/default/mdf/recruitment/recruitment.html?cid=test-cid&ccId=1&jobId=600348&lang=en_US"
    );

    expect(job.source_platform).toBe("adp");
    expect(job.company_name).toBe("Parallels");
    expect(job.original_title).toBe("AI Automation Engineer");
    expect(job.work_mode).toBe("remote");
    expect(job.salary_range).toMatch(/CA\$120,000\.00\s+To\s+CA\$130,000\.00/i);
    expect(job.cleaned_description).toContain("Role summary");
    expect(job.cleaned_description).toContain("score each task for automation potential");
    expect(job.cleaned_description).toContain("About Parallels");
    expect(job.cleaned_description).not.toContain("Facebook");
    expect(job.cleaned_description).not.toContain("unable to complete this application due to a disability");
    expect(job.cleaned_description).not.toContain("Requisition ID");
    expect(job.cleaned_description).not.toContain("Back Apply");
    expect(job.cleaned_description).not.toContain("Copyright");
    expect(job.cleaned_description).not.toContain("#LI-Remote");
    expect(job.company_name).not.toBe("Workforcenow");
  });

  it("does not treat an ADP logo color mode as the employer name", () => {
    expect(companyFromAssetName("Logo_RGB_IT-Strat.png")).toBe("IT-Strat");
    expect(companyFromAssetName("parallels-wordmark-on-light.png")).toBe("Parallels");
    expect(
      companyFromCareerCenterBranding({
        contentLinks: [
          {
            linkTypeCode: { codeValue: "IMG_LOGO", shortName: "Logo_RGB_IT-Strat.png" },
            contentBody: { links: [{ href: "https://www.it-strat.com/", title: "Logo_RGB_IT-Strat.png" }] },
          },
          { linkTypeCode: { codeValue: "LINKS-BRND" }, contentBody: { links: [{ title: "Careers" }] } },
          {
            linkTypeCode: {
              codeValue: "WELCOME-TXT",
              longName: " Why should you join IT-Strat? The answer is simple.",
            },
          },
        ],
      })
    ).toBe("IT-Strat");
  });

  it("reads the stated employer when ADP branding only exposes a logo filename", async () => {
    const fetchMock = async (input: RequestInfo | URL) => {
      if (String(input).includes("content-links/career-center")) {
        return {
          ok: true,
          json: async () => ({
            contentLinks: [
              {
                linkTypeCode: { codeValue: "IMG_LOGO", shortName: "Logo_RGB_IT-Strat.png" },
                contentBody: { links: [{ href: "https://www.it-strat.com/" }] },
              },
              { linkTypeCode: { codeValue: "LINKS-BRND" }, contentBody: { links: [{ title: "Careers" }] } },
              {
                linkTypeCode: {
                  codeValue: "WELCOME-TXT",
                  longName: " Why should you join IT-Strat? The answer is simple.",
                },
              },
            ],
          }),
        };
      }
      return { ok: false, json: async () => ({}) };
    };
    vi.stubGlobal("fetch", fetchMock);
    try {
      const doc = makeDoc(`
        <html><head><title>Career Center | Recruitment</title></head><body>
          <img id="imgLogo" class="header-logo" alt="Company Logo" />
          <h2 class="job-description-title">Machine Learning Engineer</h2>
          <div class="job-description-location">Remote, US</div>
          <div class="job-description-data">
            <p>Information Technology Strategies, Inc. is a government IT solutions provider servicing commercial and government initiative in various parts of the United States. We are currently seeking a Machine Learning Engineer to work for our company.</p>
            <p>Summary:</p>
            <p>Client Agency is the Transportation Security Administration (TSA).</p>
            <p>Work With Us IT-Strat is a technology consulting company that holds various contract vehicles.</p>
          </div>
        </body></html>
      `);

      const job = await extractJobFromPage(
        doc,
        "https://workforcenow.adp.com/mascsr/default/mdf/recruitment/recruitment.html?cid=750c862e-b802-49e4-952d-5049b07cf887&jobId=960538&ccId=19000101_000001&lang=en_US"
      );

      expect(job.company_name).toBe("Information Technology Strategies, Inc.");
      expect(job.original_title).toBe("Machine Learning Engineer");
      expect(job.company_name).not.toBe("Rgb");
      expect(job.work_mode).toBe("remote");
    } finally {
      vi.unstubAllGlobals();
    }
  });
});
