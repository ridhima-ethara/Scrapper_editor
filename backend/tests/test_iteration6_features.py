"""
Iteration 6 Tests: Video Download Fix + Status Polling
Tests for:
- Download status endpoint (/api/tasks/{id}/download-status)
- Drive status endpoint (/api/tasks/{id}/drive-status)
- Word limit validation (5-180 words)
- Admin login
- Existing flows (auth, admin dashboard, QR review)
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials
ADMIN_EMAIL = "admin@ethara.ai"
ADMIN_PASSWORD = "Admin@123"
TASKER_EMAIL = "test_6cd41769@ethara.ai"
TASKER_PASSWORD = "Tasker@123"


class TestHealthAndBasics:
    """Basic health and connectivity tests"""
    
    def test_health_endpoint(self):
        """Test health endpoint returns healthy status"""
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
    
    def test_root_endpoint(self):
        """Test root API endpoint"""
        response = requests.get(f"{BASE_URL}/api/")
        assert response.status_code == 200
        data = response.json()
        assert "message" in data
        assert "version" in data


class TestAdminAuth:
    """Admin authentication tests"""
    
    def test_admin_login_success(self):
        """Test admin login with correct credentials"""
        session = requests.Session()
        response = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == ADMIN_EMAIL
        assert data["role"] == "admin"
        assert "_id" in data
    
    def test_admin_login_wrong_password(self):
        """Test admin login with wrong password"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": "WrongPassword123"
        })
        assert response.status_code == 401
    
    def test_auth_me_with_session(self):
        """Test /auth/me returns user info when logged in"""
        session = requests.Session()
        login_resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        assert login_resp.status_code == 200
        
        me_resp = session.get(f"{BASE_URL}/api/auth/me")
        assert me_resp.status_code == 200
        data = me_resp.json()
        assert data["email"] == ADMIN_EMAIL


class TestTaskerAuth:
    """Tasker authentication tests"""
    
    def test_tasker_login_success(self):
        """Test tasker login with correct credentials"""
        session = requests.Session()
        response = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": TASKER_EMAIL,
            "password": TASKER_PASSWORD
        })
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == TASKER_EMAIL
        assert data["role"] == "tasker"


class TestDownloadStatusEndpoint:
    """Tests for /api/tasks/{id}/download-status endpoint"""
    
    @pytest.fixture
    def tasker_session(self):
        """Get authenticated tasker session"""
        session = requests.Session()
        resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": TASKER_EMAIL,
            "password": TASKER_PASSWORD
        })
        if resp.status_code != 200:
            pytest.skip("Tasker login failed")
        return session
    
    def test_download_status_endpoint_exists(self, tasker_session):
        """Test download-status endpoint returns proper response for existing task"""
        # First get my tasks to find a task ID
        tasks_resp = tasker_session.get(f"{BASE_URL}/api/tasks/my")
        assert tasks_resp.status_code == 200
        tasks = tasks_resp.json()
        
        if not tasks:
            pytest.skip("No tasks available for testing")
        
        task_id = tasks[0]["id"]
        response = tasker_session.get(f"{BASE_URL}/api/tasks/{task_id}/download-status")
        assert response.status_code == 200
        data = response.json()
        assert "download_status" in data
        assert "has_local" in data
        # download_status should be one of: pending, downloading, completed, failed
        assert data["download_status"] in ["pending", "downloading", "completed", "failed", None]
    
    def test_download_status_nonexistent_task(self, tasker_session):
        """Test download-status returns 404 for non-existent task"""
        response = tasker_session.get(f"{BASE_URL}/api/tasks/nonexistent-task-id/download-status")
        assert response.status_code == 404


class TestDriveStatusEndpoint:
    """Tests for /api/tasks/{id}/drive-status endpoint"""
    
    @pytest.fixture
    def tasker_session(self):
        """Get authenticated tasker session"""
        session = requests.Session()
        resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": TASKER_EMAIL,
            "password": TASKER_PASSWORD
        })
        if resp.status_code != 200:
            pytest.skip("Tasker login failed")
        return session
    
    def test_drive_status_endpoint_exists(self, tasker_session):
        """Test drive-status endpoint returns proper response"""
        tasks_resp = tasker_session.get(f"{BASE_URL}/api/tasks/my")
        assert tasks_resp.status_code == 200
        tasks = tasks_resp.json()
        
        if not tasks:
            pytest.skip("No tasks available for testing")
        
        task_id = tasks[0]["id"]
        response = tasker_session.get(f"{BASE_URL}/api/tasks/{task_id}/drive-status")
        assert response.status_code == 200
        data = response.json()
        assert "drive_link" in data
        assert "drive_file_id" in data
        assert "trimmed_path" in data
        assert "ready" in data
        assert isinstance(data["ready"], bool)
    
    def test_drive_status_nonexistent_task(self, tasker_session):
        """Test drive-status returns 404 for non-existent task"""
        response = tasker_session.get(f"{BASE_URL}/api/tasks/nonexistent-task-id/drive-status")
        assert response.status_code == 404


class TestWordLimitValidation:
    """Tests for 5-180 word limit in lint endpoint"""
    
    @pytest.fixture
    def tasker_session(self):
        """Get authenticated tasker session"""
        session = requests.Session()
        resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": TASKER_EMAIL,
            "password": TASKER_PASSWORD
        })
        if resp.status_code != 200:
            pytest.skip("Tasker login failed")
        return session
    
    def get_task_id(self, session):
        """Helper to get a task ID"""
        tasks_resp = session.get(f"{BASE_URL}/api/tasks/my")
        if tasks_resp.status_code != 200:
            return None
        tasks = tasks_resp.json()
        return tasks[0]["id"] if tasks else None
    
    def test_lint_rejects_under_5_words(self, tasker_session):
        """Test lint endpoint rejects prompts with less than 5 words"""
        task_id = self.get_task_id(tasker_session)
        if not task_id:
            pytest.skip("No tasks available")
        
        # Test with 3 words
        response = tasker_session.post(f"{BASE_URL}/api/tasks/{task_id}/lint", json={
            "prompt": "Too short prompt."
        })
        assert response.status_code == 200
        data = response.json()
        assert data["passed"] == False
        # Check for word limit error
        error_types = [e["type"] for e in data["errors"]]
        assert "WORD_LIMIT" in error_types or "PROMPT_QUALITY" in error_types
    
    def test_lint_rejects_over_180_words(self, tasker_session):
        """Test lint endpoint rejects prompts with more than 180 words"""
        task_id = self.get_task_id(tasker_session)
        if not task_id:
            pytest.skip("No tasks available")
        
        # Generate 200 words
        long_prompt = "This is a test word. " * 40  # 200 words
        response = tasker_session.post(f"{BASE_URL}/api/tasks/{task_id}/lint", json={
            "prompt": long_prompt
        })
        assert response.status_code == 200
        data = response.json()
        assert data["passed"] == False
        error_types = [e["type"] for e in data["errors"]]
        assert "WORD_LIMIT" in error_types
    
    def test_lint_accepts_valid_word_count(self, tasker_session):
        """Test lint endpoint accepts prompts within 5-180 word range"""
        task_id = self.get_task_id(tasker_session)
        if not task_id:
            pytest.skip("No tasks available")
        
        # Valid prompt with ~50 words
        valid_prompt = "A beautiful sunset over the ocean with waves crashing against the rocky shore. The golden light reflects off the water creating a stunning visual display. Birds fly overhead as the day comes to a peaceful end. The colors blend from orange to purple in the sky."
        response = tasker_session.post(f"{BASE_URL}/api/tasks/{task_id}/lint", json={
            "prompt": valid_prompt
        })
        assert response.status_code == 200
        data = response.json()
        # Should pass word limit check (may have other errors like grammar)
        word_limit_errors = [e for e in data.get("errors", []) if e["type"] == "WORD_LIMIT"]
        assert len(word_limit_errors) == 0


class TestAdminDashboard:
    """Tests for admin dashboard endpoints"""
    
    @pytest.fixture
    def admin_session(self):
        """Get authenticated admin session"""
        session = requests.Session()
        resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        if resp.status_code != 200:
            pytest.skip("Admin login failed")
        return session
    
    def test_admin_metrics_endpoint(self, admin_session):
        """Test admin metrics endpoint returns dashboard data"""
        response = admin_session.get(f"{BASE_URL}/api/admin/metrics")
        assert response.status_code == 200
        data = response.json()
        assert "user_metrics" in data
        assert "dataset_metrics" in data
        assert "productivity" in data
        assert "cron_status" in data
    
    def test_admin_users_list(self, admin_session):
        """Test admin can list users"""
        response = admin_session.get(f"{BASE_URL}/api/admin/users")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        if data:
            assert "email" in data[0]
            assert "role" in data[0]
    
    def test_cron_status_endpoint(self, admin_session):
        """Test cron status endpoint"""
        response = admin_session.get(f"{BASE_URL}/api/cron/status")
        assert response.status_code == 200
        data = response.json()
        assert "running" in data or "is_running" in data or "status" in data


class TestQRReviewEndpoints:
    """Tests for QR review endpoints"""
    
    @pytest.fixture
    def admin_session(self):
        """Get authenticated admin session (admin has QR access)"""
        session = requests.Session()
        resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        if resp.status_code != 200:
            pytest.skip("Admin login failed")
        return session
    
    def test_qr_tasks_endpoint(self, admin_session):
        """Test QR tasks list endpoint"""
        response = admin_session.get(f"{BASE_URL}/api/qr/tasks")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    def test_bypass_pending_endpoint(self, admin_session):
        """Test bypass pending list endpoint"""
        response = admin_session.get(f"{BASE_URL}/api/bypass/pending")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)


class TestRelevanceValidation:
    """Tests for relevance validation endpoint"""
    
    @pytest.fixture
    def tasker_session(self):
        """Get authenticated tasker session"""
        session = requests.Session()
        resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": TASKER_EMAIL,
            "password": TASKER_PASSWORD
        })
        if resp.status_code != 200:
            pytest.skip("Tasker login failed")
        return session
    
    def test_validate_relevance_endpoint(self, tasker_session):
        """Test validate-relevance endpoint returns issues array"""
        tasks_resp = tasker_session.get(f"{BASE_URL}/api/tasks/my")
        assert tasks_resp.status_code == 200
        tasks = tasks_resp.json()
        
        if not tasks:
            pytest.skip("No tasks available")
        
        task_id = tasks[0]["id"]
        response = tasker_session.post(f"{BASE_URL}/api/tasks/{task_id}/validate-relevance")
        assert response.status_code == 200
        data = response.json()
        assert "issues" in data
        assert "passed" in data
        assert isinstance(data["issues"], list)
        assert isinstance(data["passed"], bool)


class TestCategoriesEndpoint:
    """Tests for categories endpoint"""
    
    @pytest.fixture
    def tasker_session(self):
        """Get authenticated tasker session"""
        session = requests.Session()
        resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": TASKER_EMAIL,
            "password": TASKER_PASSWORD
        })
        if resp.status_code != 200:
            pytest.skip("Tasker login failed")
        return session
    
    def test_categories_endpoint(self, tasker_session):
        """Test categories endpoint returns category data"""
        response = tasker_session.get(f"{BASE_URL}/api/videos/categories")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list) or isinstance(data, dict)
        if isinstance(data, list) and data:
            assert "category" in data[0]
            assert "subcategory" in data[0]


class TestTaskWorkflow:
    """Tests for task workflow endpoints"""
    
    @pytest.fixture
    def tasker_session(self):
        """Get authenticated tasker session"""
        session = requests.Session()
        resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": TASKER_EMAIL,
            "password": TASKER_PASSWORD
        })
        if resp.status_code != 200:
            pytest.skip("Tasker login failed")
        return session
    
    def test_my_tasks_endpoint(self, tasker_session):
        """Test my tasks endpoint"""
        response = tasker_session.get(f"{BASE_URL}/api/tasks/my")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    def test_get_task_by_id(self, tasker_session):
        """Test get task by ID"""
        tasks_resp = tasker_session.get(f"{BASE_URL}/api/tasks/my")
        tasks = tasks_resp.json()
        
        if not tasks:
            pytest.skip("No tasks available")
        
        task_id = tasks[0]["id"]
        response = tasker_session.get(f"{BASE_URL}/api/tasks/{task_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == task_id
        assert "video_id" in data
        assert "step" in data


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
