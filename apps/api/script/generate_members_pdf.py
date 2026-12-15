#!/usr/bin/env python3
"""
Script to generate a PDF file with members information from the database.
Run: python script/generate_members_pdf.py [--output output.pdf] [--status active] [--env dev]
Or run in Docker: make generate-pdf env=local
"""

import asyncio
import argparse
import os
import re
import sys
from datetime import datetime
from pathlib import Path

# Load environment variables from .envs directory before importing database
def load_env_files(env_name='local'):
    """Load environment variables from .envs/{env}/.env.* files"""
    env_dir = Path(__file__).parent.parent / '.envs' / env_name
    if not env_dir.exists():
        print(f"⚠️  Warning: Environment directory not found: {env_dir}")
        return
    
    env_files = sorted(env_dir.glob('.env.*'))
    for env_file in env_files:
        if env_file.is_file():
            print(f"📥 Loading env file: {env_file}")
            with open(env_file, 'r') as f:
                for line in f:
                    line = line.strip()
                    # Skip comments and empty lines
                    if not line or line.startswith('#'):
                        continue
                    # Parse KEY=VALUE
                    if '=' in line:
                        key, value = line.split('=', 1)
                        # Remove quotes if present
                        value = value.strip('"').strip("'")
                        os.environ[key.strip()] = value

# Add parent directory to path to import src modules
sys.path.insert(0, str(Path(__file__).parent.parent))

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter, A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
except ImportError:
    print("reportlab is required. Install with: poetry add reportlab")
    sys.exit(1)

# Load environment variables before importing database
env_name = os.getenv('ENV', 'local')
load_env_files(env_name)

from src.core.database import Database, database
from decouple import config


class MembersPDFGenerator:
    def __init__(self, db: Database = database):
        self.db = db
        self.styles = getSampleStyleSheet()
        self._setup_styles()

    def _setup_styles(self):
        """Setup custom styles for the PDF"""
        # Title style
        self.title_style = ParagraphStyle(
            'CustomTitle',
            parent=self.styles['Heading1'],
            fontSize=24,
            textColor=colors.HexColor('#1a472a'),
            spaceAfter=30,
            alignment=1,  # Center alignment
        )
        
        # Header style
        self.header_style = ParagraphStyle(
            'CustomHeader',
            parent=self.styles['Heading2'],
            fontSize=14,
            textColor=colors.HexColor('#2d5016'),
            spaceAfter=12,
        )
        
        # Normal text style
        self.normal_style = ParagraphStyle(
            'CustomNormal',
            parent=self.styles['Normal'],
            fontSize=10,
            spaceAfter=6,
        )

    def _is_initial_only(self, name):
        """
        Check if a name is only an initial (single character, possibly with period).
        
        Args:
            name: Name string to check
        
        Returns:
            True if name is only an initial, False otherwise
        """
        if not name:
            return False
        # Remove leading/trailing whitespace and periods
        cleaned = name.strip().rstrip('.')
        # Check if it's a single character (letter)
        return len(cleaned) == 1 and cleaned.isalpha()
    
    async def fetch_members_data(self, status_filter=None, exclude_initials=True):
        """
        Fetch members data from the database.
        
        Args:
            status_filter: Optional status filter (e.g., 'active', 'expired')
            exclude_initials: If True, exclude members with only initials in first_name or last_name (default: True)
        
        Returns:
            List of member records with membership information
        """
        # Build the query to get members with their membership information
        query = """
            SELECT 
                a.id,
                a.title,
                a.first_name,
                a.middle_name,
                a.last_name,
                a.gender,
                a.date_of_birth,
                a.email,
                a.phone_number,
                a.tybid,
                a.account_type,
                a.address,
                a.is_active,
                a.created_at,
                am.id as membership_id,
                am.membership_number,
                am.status as membership_status,
                am.start_date,
                am.end_date,
                am.renewal_date,
                am.auto_renewal,
                mp.plan_name,
                mp.membership_type,
                mp.duration_months,
                mp.base_price,
                mp.final_price
            FROM accounts a
            LEFT JOIN account_memberships am ON a.id = am.account_id
            LEFT JOIN membership_plans mp ON am.membership_plan_id = mp.id
            WHERE a.account_type = 'golfer'
        """
        
        params = []
        if status_filter:
            query += " AND am.status = $1"
            params.append(status_filter)
        
        query += " ORDER BY a.last_name, a.first_name, am.start_date DESC"
        
        members = await self.db.select(query, tuple(params) if params else None)
        
        # Filter out members with digits in their names
        filtered_members = []
        for member in members:
            first_name = str(member.get('first_name') or '').strip()
            last_name = str(member.get('last_name') or '').strip()
            middle_name = str(member.get('middle_name') or '').strip()
            
            # Check if any name field contains digits
            if (first_name and re.search(r'\d', first_name)) or \
               (last_name and re.search(r'\d', last_name)) or \
               (middle_name and re.search(r'\d', middle_name)):
                continue  # Skip this member
            
            # Check if first_name or last_name is only an initial (if exclude_initials is True)
            if exclude_initials:
                if self._is_initial_only(first_name) or self._is_initial_only(last_name):
                    continue  # Skip this member
            
            filtered_members.append(member)
        
        return filtered_members

    def format_date(self, date_value):
        """Format date value for display"""
        if not date_value:
            return "N/A"
        if isinstance(date_value, str):
            try:
                date_value = datetime.fromisoformat(date_value.replace('Z', '+00:00'))
            except:
                return date_value
        if hasattr(date_value, 'strftime'):
            return date_value.strftime('%Y-%m-%d')
        return str(date_value)

    def format_currency(self, amount):
        """Format currency amount"""
        if amount is None:
            return "N/A"
        try:
            return f"₦{float(amount):,.2f}"
        except:
            return str(amount)

    def format_address(self, address):
        """Format address JSONB field"""
        if not address:
            return "N/A"
        if isinstance(address, dict):
            parts = []
            if address.get('street'):
                parts.append(address['street'])
            if address.get('city'):
                parts.append(address['city'])
            if address.get('state'):
                parts.append(address['state'])
            if address.get('zip'):
                parts.append(address['zip'])
            if address.get('country'):
                parts.append(address['country'])
            return ", ".join(parts) if parts else "N/A"
        return str(address)

    def generate_pdf(self, members_data, output_path="storage/membership/members_report.pdf", use_na=True):
        """
        Generate PDF with members information in a single table format.
        
        Args:
            members_data: List of member records
            output_path: Path to save the PDF file
            use_na: If True, show "N/A" for empty fields. If False, leave empty fields blank.
        """
        # Ensure the directory exists
        output_path_obj = Path(output_path)
        output_path_obj.parent.mkdir(parents=True, exist_ok=True)
        
        doc = SimpleDocTemplate(
            str(output_path),
            pagesize=A4,
            rightMargin=0.5*inch,
            leftMargin=0.5*inch,
            topMargin=0.75*inch,
            bottomMargin=0.75*inch
        )
        
        story = []
        
        # Title
        title = Paragraph("TYB-IGRCC MEMBERS LIST", self.title_style)
        story.append(title)
        story.append(Spacer(1, 0.3*inch))
        
        if not members_data:
            story.append(Paragraph("No members found in the database.", self.normal_style))
            doc.build(story)
            return
        
        # Prepare table data with specified columns
        # Columns: S/NO, First Name, Middle Name, Last Name, TYB Number, Member Number, Membership Plan Name, Membership Status
        # Use Paragraph for text wrapping to prevent overflow
        header_style = ParagraphStyle('TableHeader', parent=self.normal_style, fontSize=8, fontName='Helvetica-Bold')
        cell_style = ParagraphStyle('TableCell', parent=self.normal_style, fontSize=7, fontName='Helvetica')
        
        table_data = [[
            Paragraph('S/NO', header_style),
            Paragraph('First Name', header_style),
            Paragraph('Middle Name', header_style),
            Paragraph('Last Name', header_style),
            Paragraph('TYB Number', header_style),
            Paragraph('Membership No', header_style),
            Paragraph('Membership Plan', header_style),
            Paragraph('Membership Status', header_style)
        ]]
        
        # Process members - one row per membership (or one row if no membership)
        row_num = 1
        seen_accounts = set()
        
        # Determine empty value based on use_na parameter
        empty_value = 'N/A' if use_na else ''
        
        for member in members_data:
            account_id = member.get('id')
            
            # Helper function to create paragraph with text wrapping
            def make_cell(text):
                if text:
                    return Paragraph(str(text), cell_style)
                else:
                    return Paragraph(empty_value, cell_style)
            
            # If member has membership, add row for each membership
            if member.get('membership_id'):
                table_data.append([
                    make_cell(str(row_num)),
                    make_cell(member.get('first_name')),
                    make_cell(member.get('middle_name')),
                    make_cell(member.get('last_name')),
                    make_cell(member.get('tybid')),
                    make_cell(member.get('membership_number')),
                    make_cell(member.get('plan_name')),
                    make_cell(member.get('membership_status').title() if member.get('membership_status') else None),
                ])
                row_num += 1
                seen_accounts.add(account_id)
            elif account_id not in seen_accounts:
                # Member without membership - still show them
                table_data.append([
                    make_cell(str(row_num)),
                    make_cell(member.get('first_name')),
                    make_cell(member.get('middle_name')),
                    make_cell(member.get('last_name')),
                    make_cell(member.get('tybid')),
                    make_cell(None),
                    make_cell(None),
                    make_cell(None),
                ])
                row_num += 1
                seen_accounts.add(account_id)
        
        # Create table with adjusted column widths to fit A4 page
        # A4 width: 8.27 inches, margins: 0.5*2 = 1.0 inch, available: 7.27 inches
        # 8 columns: S/NO, First Name, Middle Name, Last Name, TYB Number, Member Number, Plan Name, Status
        col_widths = [0.35*inch, 0.85*inch, 0.75*inch, 0.85*inch, 0.7*inch, 0.95*inch, 1.4*inch, 0.9*inch]
        # Total: 0.35 + 0.85 + 0.75 + 0.85 + 0.7 + 0.95 + 1.4 + 0.9 = 6.75 inches (fits well)
        
        members_table = Table(table_data, colWidths=col_widths, repeatRows=1)
        members_table.setStyle(TableStyle([
            # Header row styling
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2d5016')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('ALIGN', (0, 0), (0, -1), 'CENTER'),  # Center S/NO column
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
            ('TOPPADDING', (0, 0), (-1, 0), 10),
            # Data rows styling
            ('BACKGROUND', (0, 1), (-1, -1), colors.white),
            ('GRID', (0, 0), (-1, -1), 1, colors.grey),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f5f5f0')]),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 4),
            ('RIGHTPADDING', (0, 0), (-1, -1), 4),
            ('TOPPADDING', (0, 1), (-1, -1), 4),
            ('BOTTOMPADDING', (0, 1), (-1, -1), 4),
        ]))
        
        story.append(members_table)
        
        # Build PDF
        doc.build(story)
        print(f"✅ PDF generated successfully: {output_path}")
        print(f"📊 Total rows: {row_num - 1}")


async def main():
    """Main function to run the script"""
    parser = argparse.ArgumentParser(description='Generate PDF report of members information')
    parser.add_argument(
        '--output', '-o',
        type=str,
        default='storage/membership/members_report.pdf',
        help='Output PDF file path (default: storage/membership/members_report.pdf)'
    )
    parser.add_argument(
        '--status', '-s',
        type=str,
        choices=['active', 'expired', 'cancelled', 'suspended', 'paid', 'new'],
        help='Filter members by membership status'
    )
    parser.add_argument(
        '--env', '-e',
        type=str,
        default=os.getenv('ENV', 'local'),
        help='Environment name (default: local)'
    )
    parser.add_argument(
        '--use-na', '--use_na',
        action='store_true',
        default=True,
        help='Show "N/A" for empty fields (default: True). Use --no-use-na to leave empty fields blank.'
    )
    parser.add_argument(
        '--no-use-na', '--no_use_na',
        dest='use_na',
        action='store_false',
        help='Leave empty fields blank instead of showing "N/A"'
    )
    parser.add_argument(
        '--exclude-initials', '--exclude_initials',
        action='store_true',
        default=True,
        help='Exclude members with only initials in first_name or last_name (default: True). Use --no-exclude-initials to include them.'
    )
    parser.add_argument(
        '--no-exclude-initials', '--no_exclude_initials',
        dest='exclude_initials',
        action='store_false',
        help='Include members with only initials in first_name or last_name'
    )
    
    args = parser.parse_args()
    
    # Reload env files if env argument is provided
    if args.env:
        load_env_files(args.env)
        os.environ['ENV'] = args.env
    
    # Initialize database
    db = Database()
    try:
        await db.initialize()
        print("✅ Database connection established")
        
        # Generate PDF
        generator = MembersPDFGenerator(db)
        print(f"📥 Fetching members data...")
        members_data = await generator.fetch_members_data(
            status_filter=args.status,
            exclude_initials=args.exclude_initials
        )
        print(f"📊 Found {len(members_data)} member records")
        
        print(f"📄 Generating PDF...")
        generator.generate_pdf(members_data, args.output, use_na=args.use_na)
        
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())

