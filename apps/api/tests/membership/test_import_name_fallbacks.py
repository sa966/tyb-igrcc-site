
import pytest
import uuid
import pandas as pd
import io
from httpx import AsyncClient

@pytest.mark.asyncio
@pytest.mark.integration
async def test_import_name_fallbacks(client: AsyncClient, test_db, admin_headers):
    """
    Test that the import process handles missing name parts by using other parts as fallbacks
    and skips rows with no names at all.
    """
    unique_suffix = str(uuid.uuid4())[:8]
    data = [
        {
            "first_name": "OnlyFirst",
            "last_name": "",
            "middle_name": "",
            "email": f"f1_{unique_suffix}@example.com",
            "status": "active"
        },
        {
            "first_name": "John Doe", # Should split
            "last_name": "",
            "middle_name": "",
            "email": f"f2_{unique_suffix}@example.com",
            "status": "active"
        },
        {
            "first_name": "",
            "last_name": "",
            "middle_name": "OnlyMiddle",
            "email": f"f3_{unique_suffix}@example.com",
            "status": "active"
        },
        {
            "first_name": "",
            "last_name": "OnlyLast",
            "middle_name": "",
            "email": f"f4_{unique_suffix}@example.com",
            "status": "active"
        },
        {
            "first_name": "",
            "last_name": "",
            "middle_name": "", # Should skip
            "email": f"f5_{unique_suffix}@example.com",
            "status": "active"
        }
    ]
    
    df = pd.DataFrame(data)
    excel_io = io.BytesIO()
    df.to_excel(excel_io, index=False, engine='openpyxl')
    excel_content = excel_io.getvalue()
    
    files = {"file": ("names.xlsx", excel_content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
    
    plan_res = await test_db.select("SELECT id FROM membership_plans WHERE is_active = true LIMIT 1")
    plan_id = str(plan_res[0]["id"])
    
    headers = admin_headers.copy()
    headers.pop("Content-Type", None)
    
    response = await client.post(
        "/memberships/import/?format=excel",
        files=files,
        data={"membership_plan_id": plan_id},
        headers=headers
    )
    assert response.status_code == 200
    resp_json = response.json()
    data_res = resp_json.get("data", {})
    
    # 4 rows should be created, 1 skipped
    assert data_res.get("created") == 4
    assert len(data_res.get("errors", [])) == 1
    assert "no names provided" in data_res["errors"][0]["error"]
    
    # Verify each row in database
    
    # Row 1: OnlyFirst -> first_name=OnlyFirst, last_name=OnlyFirst
    res1 = await test_db.select("SELECT first_name, last_name FROM accounts WHERE email = $1", [data[0]["email"]])
    assert res1[0]["first_name"] == "OnlyFirst"
    assert res1[0]["last_name"] == "OnlyFirst"
    
    # Row 2: John Doe -> first_name=John, last_name=Doe
    res2 = await test_db.select("SELECT first_name, last_name FROM accounts WHERE email = $1", [data[1]["email"]])
    assert res2[0]["first_name"] == "John"
    assert res2[0]["last_name"] == "Doe"
    
    # Row 3: OnlyMiddle -> first_name=OnlyMiddle, last_name=OnlyMiddle
    res3 = await test_db.select("SELECT first_name, last_name, middle_name FROM accounts WHERE email = $1", [data[2]["email"]])
    assert res3[0]["first_name"] == "OnlyMiddle"
    assert res3[0]["last_name"] == "OnlyMiddle"
    assert res3[0]["middle_name"] == "OnlyMiddle"
    
    # Row 4: OnlyLast -> first_name=OnlyLast, last_name=OnlyLast
    res4 = await test_db.select("SELECT first_name, last_name FROM accounts WHERE email = $1", [data[3]["email"]])
    assert res4[0]["first_name"] == "OnlyLast"
    assert res4[0]["last_name"] == "OnlyLast"
    
    # Row 5: f5_... should not exist
    res5 = await test_db.select("SELECT id FROM accounts WHERE email = $1", [data[4]["email"]])
    assert not res5
