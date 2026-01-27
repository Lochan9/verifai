#!/usr/bin/env python3
"""
Quick script to create an organization and get an API key.
Make sure the backend server is running first: python main.py
"""
import requests
import json
import sys

API_BASE = "http://localhost:8000"

def create_org(name: str, email: str):
    """Create an organization and return the API key."""
    url = f"{API_BASE}/api/v1/organizations"
    data = {"name": name, "email": email}
    
    try:
        response = requests.post(url, json=data)
        response.raise_for_status()
        org = response.json()
        return org
    except requests.exceptions.ConnectionError:
        print("❌ Error: Could not connect to the API server.")
        print("   Make sure the backend is running: python main.py")
        sys.exit(1)
    except requests.exceptions.HTTPError as e:
        if response.status_code == 400:
            print(f"❌ Error: {response.json().get('detail', 'Bad request')}")
            print("   The email might already be registered.")
        else:
            print(f"❌ Error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    print("=" * 60)
    print("VerifAI — Create Organization & Get API Key")
    print("=" * 60)
    print()
    
    # Get input
    name = input("Organization name: ").strip()
    if not name:
        name = "Test Company"
        print(f"   Using default: {name}")
    
    email = input("Email: ").strip()
    if not email:
        email = "test@example.com"
        print(f"   Using default: {email}")
    
    print()
    print("Creating organization...")
    
    org = create_org(name, email)
    
    print()
    print("✅ Organization created successfully!")
    print()
    print("=" * 60)
    print("YOUR API KEY:")
    print("=" * 60)
    print()
    print(f"  {org['api_key']}")
    print()
    print("=" * 60)
    print()
    print("Save this API key! Use it to sign in to the dashboard.")
    print()
    print("You can also use it in API requests:")
    print(f'  curl -H "X-API-Key: {org["api_key"]}" http://localhost:8000/api/v1/invoices')
    print()
