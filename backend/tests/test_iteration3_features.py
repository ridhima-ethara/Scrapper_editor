"""
Test suite for Iteration 3 features:
- Cron job control (start/stop/status)
- Admin password reset
- Google Drive service account status
- Download status endpoint
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestCronJobControl:
    """Tests for cron job start/stop/status endpoints"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Login as admin before each test"""
        self.session = requests.Session()
        login_resp = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        assert login_resp.status_code == 200, f"Admin login failed: {login_resp.text}"
        yield
        self.session.close()
    
    def test_cron_status_returns_stats(self):
        """GET /api/cron/status returns running status with stats"""
        resp = self.session.get(f"{BASE_URL}/api/cron/status")
        assert resp.status_code == 200
        data = resp.json()
        # Verify required fields
        assert "status" in data, "Missing 'status' field"
        assert data["status"] in ["running", "stopped"], f"Invalid status: {data['status']}"
        assert "total_discovered" in data, "Missing 'total_discovered' field"
        assert "cycle_count" in data, "Missing 'cycle_count' field"
        assert "errors" in data, "Missing 'errors' field"
        assert isinstance(data["total_discovered"], int), "total_discovered should be int"
        assert isinstance(data["cycle_count"], int), "cycle_count should be int"
        assert isinstance(data["errors"], int), "errors should be int"
    
    def test_cron_stop_works(self):
        """POST /api/cron/stop stops the cron job"""
        resp = self.session.post(f"{BASE_URL}/api/cron/stop")
        assert resp.status_code == 200
        data = resp.json()
        assert "message" in data
        assert "stopped" in data["message"].lower()
        # Verify status is now stopped
        status_resp = self.session.get(f"{BASE_URL}/api/cron/status")
        assert status_resp.status_code == 200
        assert status_resp.json()["status"] == "stopped"
    
    def test_cron_start_works(self):
        """POST /api/cron/start starts the cron job"""
        # First stop it
        self.session.post(f"{BASE_URL}/api/cron/stop")
        # Then start it
        resp = self.session.post(f"{BASE_URL}/api/cron/start")
        assert resp.status_code == 200
        data = resp.json()
        assert "message" in data
        assert "started" in data["message"].lower()
        # Verify status is now running
        status_resp = self.session.get(f"{BASE_URL}/api/cron/status")
        assert status_resp.status_code == 200
        assert status_resp.json()["status"] == "running"
    
    def test_cron_status_in_admin_metrics(self):
        """GET /api/admin/metrics includes cron_status"""
        resp = self.session.get(f"{BASE_URL}/api/admin/metrics")
        assert resp.status_code == 200
        data = resp.json()
        assert "cron_status" in data, "Missing 'cron_status' in admin metrics"
        cron = data["cron_status"]
        assert "status" in cron
        assert "total_discovered" in cron
        assert "cycle_count" in cron
        assert "errors" in cron


class TestAdminPasswordReset:
    """Tests for admin password reset functionality"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Login as admin before each test"""
        self.session = requests.Session()
        login_resp = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        assert login_resp.status_code == 200, f"Admin login failed: {login_resp.text}"
        yield
        self.session.close()
    
    def test_password_reset_success(self):
        """PUT /api/admin/users/{id}/password resets password"""
        # Get a non-admin user
        users_resp = self.session.get(f"{BASE_URL}/api/admin/users")
        assert users_resp.status_code == 200
        users = users_resp.json()
        non_admin = next((u for u in users if u["role"] != "admin"), None)
        if not non_admin:
            pytest.skip("No non-admin user to test password reset")
        
        user_id = non_admin["_id"]
        new_password = "TestNewPass123"
        
        resp = self.session.put(f"{BASE_URL}/api/admin/users/{user_id}/password", json={
            "password": new_password
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "message" in data
        assert "updated" in data["message"].lower() or "password" in data["message"].lower()
    
    def test_password_reset_too_short(self):
        """PUT /api/admin/users/{id}/password rejects short passwords"""
        users_resp = self.session.get(f"{BASE_URL}/api/admin/users")
        users = users_resp.json()
        non_admin = next((u for u in users if u["role"] != "admin"), None)
        if not non_admin:
            pytest.skip("No non-admin user to test")
        
        user_id = non_admin["_id"]
        resp = self.session.put(f"{BASE_URL}/api/admin/users/{user_id}/password", json={
            "password": "12345"  # Too short
        })
        assert resp.status_code == 400
        assert "6 characters" in resp.json().get("detail", "").lower()
    
    def test_password_reset_invalid_user(self):
        """PUT /api/admin/users/{id}/password returns 404 for invalid user"""
        resp = self.session.put(f"{BASE_URL}/api/admin/users/000000000000000000000000/password", json={
            "password": "ValidPass123"
        })
        assert resp.status_code == 404


class TestGoogleDriveStatus:
    """Tests for Google Drive service account status"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Login as admin before each test"""
        self.session = requests.Session()
        login_resp = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        assert login_resp.status_code == 200
        yield
        self.session.close()
    
    def test_drive_status_configured(self):
        """GET /api/drive/status returns configured: true"""
        resp = self.session.get(f"{BASE_URL}/api/drive/status")
        assert resp.status_code == 200
        data = resp.json()
        assert "configured" in data
        assert data["configured"] is True, "Google Drive service account should be configured"


class TestDownloadStatus:
    """Tests for video download status endpoint"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Login as admin before each test"""
        self.session = requests.Session()
        login_resp = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        assert login_resp.status_code == 200
        yield
        self.session.close()
    
    def test_download_status_for_existing_task(self):
        """GET /api/tasks/{id}/download-status returns status for existing task"""
        # Get any task
        tasks_resp = self.session.get(f"{BASE_URL}/api/qr/tasks?status=IN_PROGRESS")
        if tasks_resp.status_code != 200 or not tasks_resp.json():
            tasks_resp = self.session.get(f"{BASE_URL}/api/qr/tasks?status=SUBMITTED")
        if tasks_resp.status_code != 200 or not tasks_resp.json():
            pytest.skip("No tasks available to test download status")
        
        tasks = tasks_resp.json()
        task_id = tasks[0]["id"]
        
        resp = self.session.get(f"{BASE_URL}/api/tasks/{task_id}/download-status")
        assert resp.status_code == 200
        data = resp.json()
        assert "download_status" in data
        assert "has_local" in data
        assert data["download_status"] in ["pending", "downloading", "completed", "failed"]
        assert isinstance(data["has_local"], bool)
    
    def test_download_status_invalid_task(self):
        """GET /api/tasks/{id}/download-status returns 404 for invalid task"""
        resp = self.session.get(f"{BASE_URL}/api/tasks/invalid-task-id-12345/download-status")
        assert resp.status_code == 404


class TestCronJobRequiresAuth:
    """Tests that cron endpoints require admin authentication"""
    
    def test_cron_status_requires_auth(self):
        """GET /api/cron/status requires authentication"""
        resp = requests.get(f"{BASE_URL}/api/cron/status")
        assert resp.status_code == 401
    
    def test_cron_start_requires_auth(self):
        """POST /api/cron/start requires authentication"""
        resp = requests.post(f"{BASE_URL}/api/cron/start")
        assert resp.status_code == 401
    
    def test_cron_stop_requires_auth(self):
        """POST /api/cron/stop requires authentication"""
        resp = requests.post(f"{BASE_URL}/api/cron/stop")
        assert resp.status_code == 401


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
