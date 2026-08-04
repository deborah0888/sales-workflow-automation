from reportlab.platypus import SimpleDocTemplate, Paragraph
from reportlab.lib.styles import getSampleStyleSheet
import os

styles = getSampleStyleSheet()

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "..", "knowledge_base")
os.makedirs(OUTPUT_DIR, exist_ok=True)

documents = {
    "Company_Profile.pdf": """
AI SalesFlow CRM

AI SalesFlow CRM is an intelligent customer relationship management platform
designed for startups, mid-sized businesses, and enterprise organizations.

Core Features

• AI Lead Prioritization
• Automated Email Outreach
• Multi-Agent Workflow Automation
• Analytics Dashboard
• Calendar Integration
• CRM Reporting

Industries

Healthcare
Finance
Retail
Education
Manufacturing
""",

    "Pricing_Guide.pdf": """
Pricing Plans

Starter Plan
$49/month

Professional Plan
$99/month

Enterprise Plan
Custom Pricing

Enterprise Benefits

Dedicated Success Manager
Unlimited Workflows
Priority Support
Custom Integrations
API Access
""",

    "Product_Features.pdf": """
Product Features

Lead Prioritization

Uses machine learning to rank leads.

Email Automation

Generates personalized follow-up emails.

Workflow Automation

Coordinates multiple AI agents.

Meeting Scheduling

Schedules customer meetings.

Analytics

Provides workflow statistics and campaign insights.
""",

    "Case_Studies.pdf": """
Case Study

ABC Healthcare

After implementing AI SalesFlow CRM,

Lead conversion increased by 28%.

Sales productivity increased by 31%.

Average response time reduced by 40%.

Customer satisfaction improved significantly.
""",

    "FAQ.pdf": """
Frequently Asked Questions

Q: Does the CRM support API integrations?

A: Yes.

Q: Can meetings be scheduled automatically?

A: Yes.

Q: Does the platform use AI?

A: Yes.

Q: Does it support analytics?

A: Yes.

Q: Can workflows be customized?

A: Yes.
"""
}

for filename, content in documents.items():
    path = os.path.join(OUTPUT_DIR, filename)

    doc = SimpleDocTemplate(path)

    story = []

    for line in content.strip().split("\n"):
        story.append(Paragraph(line.strip(), styles["BodyText"]))

    doc.build(story)

print(f"Generated {len(documents)} PDFs in {OUTPUT_DIR}")