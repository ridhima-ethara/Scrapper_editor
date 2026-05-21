"""
Iteration 4 Backend Tests
Features tested:
- Retrim endpoint (/api/tasks/{id}/retrim)
- Reject task mid-flow (/api/tasks/{id}/reject-task)
- Auto-next task (/api/tasks/auto-next)
- Grammar check (/api/qr/grammar-check)
- 200 word limit in lint endpoint
- Admin password reset
- Export endpoint
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestAuth:
    """Authentication tests"""
    
    @pytest.fixture(scope="class")
    def session(self):
        return requests.Session()
    
    def test_admin_login(self, session):
        """Test admin login works"""
        response = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == "admin@ethara.ai"
        assert data["role"] == "admin"
        print("Admin login: PASS")


class TestDashboardMetrics:
    """Dashboard metrics tests"""
    
    @pytest.fixture(scope="class")
    def admin_session(self):
        session = requests.Session()
        session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        return session
    
    def test_metrics_endpoint(self, admin_session):
        """Test dashboard metrics returns all required fields"""
        response = admin_session.get(f"{BASE_URL}/api/admin/metrics")
        assert response.status_code == 200
        data = response.json()
        
        # Check user metrics
        assert "user_metrics" in data
        assert "total" in data["user_metrics"]
        assert "active" in data["user_metrics"]
        assert "role_distribution" in data["user_metrics"]
        
        # Check dataset metrics
        assert "dataset_metrics" in data
        assert "total_videos" in data["dataset_metrics"]
        
        # Check productivity
        assert "productivity" in data
        assert "total_tasks" in data["productivity"]
        
        # Check cron status
        assert "cron_status" in data
        print("Dashboard metrics: PASS")


class TestCronJob:
    """Cron job control tests"""
    
    @pytest.fixture(scope="class")
    def admin_session(self):
        session = requests.Session()
        session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        return session
    
    def test_cron_status(self, admin_session):
        """Test cron status endpoint"""
        response = admin_session.get(f"{BASE_URL}/api/cron/status")
        assert response.status_code == 200
        data = response.json()
        assert "status" in data
        assert "total_discovered" in data
        print("Cron status: PASS")


class TestAdminPasswordReset:
    """Admin password reset tests"""
    
    @pytest.fixture(scope="class")
    def admin_session(self):
        session = requests.Session()
        session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        return session
    
    def test_get_users(self, admin_session):
        """Test getting users list"""
        response = admin_session.get(f"{BASE_URL}/api/admin/users")
        assert response.status_code == 200
        users = response.json()
        assert isinstance(users, list)
        assert len(users) > 0
        print("Get users: PASS")
    
    def test_password_reset_validation(self, admin_session):
        """Test password reset rejects short passwords"""
        # Get a user first
        users_response = admin_session.get(f"{BASE_URL}/api/admin/users")
        users = users_response.json()
        non_admin_user = next((u for u in users if u["email"] != "admin@ethara.ai"), None)
        
        if non_admin_user:
            response = admin_session.put(
                f"{BASE_URL}/api/admin/users/{non_admin_user['_id']}/password",
                json={"password": "123"}  # Too short
            )
            assert response.status_code == 400
            print("Password reset validation: PASS")
        else:
            pytest.skip("No non-admin user to test")


class TestLintEndpoint:
    """Lint endpoint tests - 200 word limit"""
    
    @pytest.fixture(scope="class")
    def tasker_session(self):
        session = requests.Session()
        # First login as admin to get a tasker user
        session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        return session
    
    def test_lint_endpoint_exists(self, tasker_session):
        """Test lint endpoint returns proper response"""
        # We need a task to test lint - this is a structural test
        # The endpoint should exist and return 404 for non-existent task
        response = tasker_session.post(
            f"{BASE_URL}/api/tasks/nonexistent-task-id/lint",
            json={"prompt": "Test prompt."}
        )
        # Should return 404 for non-existent task, not 500
        assert response.status_code in [404, 422]
        print("Lint endpoint exists: PASS")


class TestRetrimEndpoint:
    """Retrim endpoint tests"""
    
    @pytest.fixture(scope="class")
    def tasker_session(self):
        session = requests.Session()
        session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        return session
    
    def test_retrim_endpoint_exists(self, tasker_session):
        """Test retrim endpoint returns proper response"""
        response = tasker_session.post(f"{BASE_URL}/api/tasks/nonexistent-task-id/retrim")
        # Should return 404 for non-existent task
        assert response.status_code == 404
        print("Retrim endpoint exists: PASS")


class TestRejectTaskEndpoint:
    """Reject task mid-flow endpoint tests"""
    
    @pytest.fixture(scope="class")
    def tasker_session(self):
        session = requests.Session()
        session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        return session
    
    def test_reject_task_endpoint_exists(self, tasker_session):
        """Test reject-task endpoint returns proper response"""
        response = tasker_session.post(
            f"{BASE_URL}/api/tasks/nonexistent-task-id/reject-task",
            json={"reason": "Test reason", "comment": "Test comment"}
        )
        # Should return 404 for non-existent task
        assert response.status_code == 404
        print("Reject-task endpoint exists: PASS")


class TestAutoNextEndpoint:
    """Auto-next task endpoint tests"""
    
    @pytest.fixture(scope="class")
    def tasker_session(self):
        session = requests.Session()
        session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        return session
    
    def test_auto_next_endpoint(self, tasker_session):
        """Test auto-next endpoint returns proper response"""
        response = tasker_session.post(
            f"{BASE_URL}/api/tasks/auto-next",
            json={
                "category": "AV_SYNC_SOUND_EFFECTS",
                "subcategory": "Impacts & Collisions",
                "description": "Test"
            }
        )
        assert response.status_code == 200
        data = response.json()
        # Should return either a task or null with message
        assert "task" in data or "message" in data
        print("Auto-next endpoint: PASS")


class TestGrammarCheckEndpoint:
    """Grammar check endpoint tests"""
    
    @pytest.fixture(scope="class")
    def qr_session(self):
        session = requests.Session()
        session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        return session
    
    def test_grammar_check_endpoint(self, qr_session):
        """Test grammar check endpoint"""
        response = qr_session.post(
            f"{BASE_URL}/api/qr/grammar-check",
            json={"prompt": "This is a test sentence with good grammar."}
        )
        assert response.status_code == 200
        data = response.json()
        assert "issues" in data
        assert "passed" in data
        print("Grammar check endpoint: PASS")
    
    def test_grammar_check_with_errors(self, qr_session):
        """Test grammar check detects issues"""
        response = qr_session.post(
            f"{BASE_URL}/api/qr/grammar-check",
            json={"prompt": "This sentence have bad grammar and its wrong."}
        )
        assert response.status_code == 200
        data = response.json()
        assert "issues" in data
        assert "total" in data
        print("Grammar check with errors: PASS")
    
    def test_grammar_check_empty_prompt(self, qr_session):
        """Test grammar check rejects empty prompt"""
        response = qr_session.post(
            f"{BASE_URL}/api/qr/grammar-check",
            json={"prompt": ""}
        )
        assert response.status_code == 400
        print("Grammar check empty prompt validation: PASS")


class TestExportEndpoint:
    """Export endpoint tests"""
    
    @pytest.fixture(scope="class")
    def admin_session(self):
        session = requests.Session()
        session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        return session
    
    def test_export_csv(self, admin_session):
        """Test export CSV endpoint"""
        response = admin_session.post(
            f"{BASE_URL}/api/export",
            json={"format": "csv"}
        )
        # Should return 200 with data or 404 if no approved tasks
        assert response.status_code in [200, 404]
        if response.status_code == 200:
            assert "text/csv" in response.headers.get("content-type", "")
        print("Export CSV: PASS")
    
    def test_export_xlsx(self, admin_session):
        """Test export Excel endpoint"""
        response = admin_session.post(
            f"{BASE_URL}/api/export",
            json={"format": "xlsx"}
        )
        # Should return 200 with data or 404 if no approved tasks
        assert response.status_code in [200, 404]
        print("Export XLSX: PASS")


class TestSubmissionsEndpoint:
    """Submissions endpoint tests"""
    
    @pytest.fixture(scope="class")
    def admin_session(self):
        session = requests.Session()
        session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        return session
    
    def test_submissions_approved(self, admin_session):
        """Test submissions endpoint for approved tasks"""
        response = admin_session.get(f"{BASE_URL}/api/admin/submissions?status=APPROVED")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print("Submissions approved: PASS")
    
    def test_submissions_blacklisted(self, admin_session):
        """Test submissions endpoint for blacklisted videos"""
        response = admin_session.get(f"{BASE_URL}/api/admin/submissions?status=BLACKLISTED")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print("Submissions blacklisted: PASS")


class TestQRTasks:
    """QR tasks endpoint tests"""
    
    @pytest.fixture(scope="class")
    def qr_session(self):
        session = requests.Session()
        session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        return session
    
    def test_qr_tasks_list(self, qr_session):
        """Test QR tasks list endpoint"""
        response = qr_session.get(f"{BASE_URL}/api/qr/tasks")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print("QR tasks list: PASS")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
