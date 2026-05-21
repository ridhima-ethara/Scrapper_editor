"""
Iteration 7 Backend Tests
Tests for:
1. Video approve no longer triggers download (download_status should NOT be set)
2. Trim save triggers section download (uses yt-dlp --download-sections)
3. Backend trim endpoint sets download_status to downloading
4. Drive status polling endpoint still works
5. All admin features still work (login, dashboard, users, submissions)
6. QR review flow still works
7. Word limit 5-180 still enforced
"""

import pytest
import requests
import os
import time

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestHealthAndAuth:
    """Basic health and authentication tests"""
    
    def test_health_endpoint(self):
        """Test health endpoint"""
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        print("Health endpoint: PASS")
    
    def test_admin_login(self):
        """Test admin login"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == "admin@ethara.ai"
        assert data["role"] == "admin"
        print("Admin login: PASS")
        return response.cookies
    
    def test_tasker_login(self):
        """Test tasker login"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "test_6cd41769@ethara.ai",
            "password": "Tasker@123"
        })
        assert response.status_code == 200
        data = response.json()
        assert data["role"] == "tasker"
        print("Tasker login: PASS")
        return response.cookies


class TestVideoApproveNoDownload:
    """Test that video approve no longer triggers download"""
    
    def test_approve_does_not_set_download_status(self):
        """Verify that approving a video does NOT set download_status"""
        # Login as tasker
        session = requests.Session()
        login_resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "test_6cd41769@ethara.ai",
            "password": "Tasker@123"
        })
        assert login_resp.status_code == 200
        
        # Get categories
        cats_resp = session.get(f"{BASE_URL}/api/videos/categories")
        assert cats_resp.status_code == 200
        categories = cats_resp.json()
        
        if not categories:
            pytest.skip("No categories available")
        
        # Get first category
        if isinstance(categories, list):
            cat = categories[0]
            category = cat.get("category", "")
            subcategory = cat.get("subcategory", "")
            description = cat.get("description", "")
        else:
            pytest.skip("Unexpected categories format")
        
        # Assign a task
        assign_resp = session.post(f"{BASE_URL}/api/tasks/assign", json={
            "category": category,
            "subcategory": subcategory,
            "description": description
        })
        
        if assign_resp.status_code == 404:
            pytest.skip("No available videos for this category")
        
        assert assign_resp.status_code == 200
        task = assign_resp.json()
        task_id = task["id"]
        print(f"Assigned task: {task_id}")
        
        # Approve the video
        review_resp = session.post(f"{BASE_URL}/api/tasks/{task_id}/review", json={
            "action": "approve"
        })
        assert review_resp.status_code == 200
        print("Video approved")
        
        # Check task status - download_status should NOT be set
        task_resp = session.get(f"{BASE_URL}/api/tasks/{task_id}")
        assert task_resp.status_code == 200
        task_data = task_resp.json()
        
        # Verify step moved to TRIM
        assert task_data["step"] == "TRIM", f"Expected step TRIM, got {task_data['step']}"
        print(f"Step is TRIM: PASS")
        
        # Verify download_status is NOT set (should be None or not present)
        download_status = task_data.get("download_status")
        assert download_status is None or download_status == "pending", \
            f"Expected download_status to be None/pending after approve, got {download_status}"
        print(f"Download status not set after approve: PASS (status={download_status})")
        
        return task_id


class TestTrimTriggersDownload:
    """Test that trim save triggers section download"""
    
    def test_trim_sets_download_status(self):
        """Verify that saving trim sets download_status to downloading"""
        session = requests.Session()
        login_resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "test_6cd41769@ethara.ai",
            "password": "Tasker@123"
        })
        assert login_resp.status_code == 200
        
        # Get my tasks in TRIM step
        tasks_resp = session.get(f"{BASE_URL}/api/tasks/my")
        assert tasks_resp.status_code == 200
        tasks = tasks_resp.json()
        
        # Find a task in TRIM step
        trim_task = None
        for t in tasks:
            if t.get("step") == "TRIM" and t.get("status") == "IN_PROGRESS":
                trim_task = t
                break
        
        if not trim_task:
            pytest.skip("No task in TRIM step available")
        
        task_id = trim_task["id"]
        duration = trim_task.get("duration", 60)
        print(f"Found task in TRIM step: {task_id}, duration: {duration}s")
        
        # Save trim (8-15 seconds required)
        trim_start = 0
        trim_end = min(10, duration)  # 10 seconds or less if video is shorter
        
        if trim_end - trim_start < 8:
            trim_end = trim_start + 10
        
        trim_resp = session.post(f"{BASE_URL}/api/tasks/{task_id}/trim", json={
            "trim_start": trim_start,
            "trim_end": trim_end
        })
        
        assert trim_resp.status_code == 200
        trim_data = trim_resp.json()
        print(f"Trim saved: {trim_data}")
        
        # Check task status - download_status should be "downloading"
        task_resp = session.get(f"{BASE_URL}/api/tasks/{task_id}")
        assert task_resp.status_code == 200
        task_data = task_resp.json()
        
        download_status = task_data.get("download_status")
        assert download_status == "downloading", \
            f"Expected download_status 'downloading' after trim, got {download_status}"
        print(f"Download status set to 'downloading' after trim: PASS")
        
        # Verify step moved to METADATA
        assert task_data["step"] == "METADATA", f"Expected step METADATA, got {task_data['step']}"
        print(f"Step moved to METADATA: PASS")
        
        return task_id


class TestDriveStatusPolling:
    """Test drive status polling endpoint"""
    
    def test_drive_status_endpoint(self):
        """Test GET /api/tasks/{task_id}/drive-status"""
        session = requests.Session()
        login_resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "test_6cd41769@ethara.ai",
            "password": "Tasker@123"
        })
        assert login_resp.status_code == 200
        
        # Get my tasks
        tasks_resp = session.get(f"{BASE_URL}/api/tasks/my")
        assert tasks_resp.status_code == 200
        tasks = tasks_resp.json()
        
        if not tasks:
            pytest.skip("No tasks available")
        
        task_id = tasks[0]["id"]
        
        # Test drive-status endpoint
        drive_resp = session.get(f"{BASE_URL}/api/tasks/{task_id}/drive-status")
        assert drive_resp.status_code == 200
        drive_data = drive_resp.json()
        
        # Verify response structure
        assert "drive_link" in drive_data
        assert "drive_file_id" in drive_data
        assert "trimmed_path" in drive_data
        assert "ready" in drive_data
        print(f"Drive status endpoint: PASS - {drive_data}")


class TestWordLimitEnforcement:
    """Test 5-180 word limit enforcement"""
    
    def test_lint_rejects_under_5_words(self):
        """Test that lint rejects prompts under 5 words"""
        session = requests.Session()
        login_resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "test_6cd41769@ethara.ai",
            "password": "Tasker@123"
        })
        assert login_resp.status_code == 200
        
        # Get a task
        tasks_resp = session.get(f"{BASE_URL}/api/tasks/my")
        tasks = tasks_resp.json()
        
        if not tasks:
            pytest.skip("No tasks available")
        
        task_id = tasks[0]["id"]
        
        # Test lint with short prompt (under 5 words)
        lint_resp = session.post(f"{BASE_URL}/api/tasks/{task_id}/lint", json={
            "prompt": "Too short."
        })
        assert lint_resp.status_code == 200
        lint_data = lint_resp.json()
        
        assert lint_data["passed"] == False, "Lint should fail for prompts under 5 words"
        
        # Check for WORD_LIMIT error
        error_types = [e["type"] for e in lint_data.get("errors", [])]
        assert "WORD_LIMIT" in error_types, f"Expected WORD_LIMIT error, got {error_types}"
        print("Lint rejects under 5 words: PASS")
    
    def test_lint_rejects_over_180_words(self):
        """Test that lint rejects prompts over 180 words"""
        session = requests.Session()
        login_resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "test_6cd41769@ethara.ai",
            "password": "Tasker@123"
        })
        assert login_resp.status_code == 200
        
        # Get a task
        tasks_resp = session.get(f"{BASE_URL}/api/tasks/my")
        tasks = tasks_resp.json()
        
        if not tasks:
            pytest.skip("No tasks available")
        
        task_id = tasks[0]["id"]
        
        # Test lint with long prompt (over 180 words)
        long_prompt = " ".join(["word"] * 200) + "."
        lint_resp = session.post(f"{BASE_URL}/api/tasks/{task_id}/lint", json={
            "prompt": long_prompt
        })
        assert lint_resp.status_code == 200
        lint_data = lint_resp.json()
        
        assert lint_data["passed"] == False, "Lint should fail for prompts over 180 words"
        
        # Check for WORD_LIMIT error
        error_types = [e["type"] for e in lint_data.get("errors", [])]
        assert "WORD_LIMIT" in error_types, f"Expected WORD_LIMIT error, got {error_types}"
        print("Lint rejects over 180 words: PASS")
    
    def test_lint_accepts_valid_prompt(self):
        """Test that lint accepts prompts within 5-180 words"""
        session = requests.Session()
        login_resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "test_6cd41769@ethara.ai",
            "password": "Tasker@123"
        })
        assert login_resp.status_code == 200
        
        # Get a task
        tasks_resp = session.get(f"{BASE_URL}/api/tasks/my")
        tasks = tasks_resp.json()
        
        if not tasks:
            pytest.skip("No tasks available")
        
        task_id = tasks[0]["id"]
        
        # Test lint with valid prompt (between 5-180 words)
        valid_prompt = "This is a valid prompt with enough words to pass the minimum requirement and describe the video content properly."
        lint_resp = session.post(f"{BASE_URL}/api/tasks/{task_id}/lint", json={
            "prompt": valid_prompt
        })
        assert lint_resp.status_code == 200
        lint_data = lint_resp.json()
        
        # Check no WORD_LIMIT errors
        word_limit_errors = [e for e in lint_data.get("errors", []) if e["type"] == "WORD_LIMIT"]
        assert len(word_limit_errors) == 0, f"Should not have WORD_LIMIT errors for valid prompt, got {word_limit_errors}"
        print("Lint accepts valid prompt (5-180 words): PASS")


class TestAdminFeatures:
    """Test admin features still work"""
    
    def test_admin_dashboard_metrics(self):
        """Test admin dashboard metrics endpoint"""
        session = requests.Session()
        login_resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        assert login_resp.status_code == 200
        
        metrics_resp = session.get(f"{BASE_URL}/api/admin/metrics")
        assert metrics_resp.status_code == 200
        metrics = metrics_resp.json()
        
        assert "user_metrics" in metrics
        assert "dataset_metrics" in metrics
        assert "productivity" in metrics
        print(f"Admin metrics: PASS - {metrics}")
    
    def test_admin_users_list(self):
        """Test admin users list endpoint"""
        session = requests.Session()
        login_resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        assert login_resp.status_code == 200
        
        users_resp = session.get(f"{BASE_URL}/api/admin/users")
        assert users_resp.status_code == 200
        users = users_resp.json()
        
        assert isinstance(users, list)
        assert len(users) > 0
        print(f"Admin users list: PASS - {len(users)} users")
    
    def test_admin_submissions(self):
        """Test admin submissions endpoint"""
        session = requests.Session()
        login_resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        assert login_resp.status_code == 200
        
        submissions_resp = session.get(f"{BASE_URL}/api/admin/submissions?status=APPROVED")
        assert submissions_resp.status_code == 200
        print("Admin submissions: PASS")


class TestQRReviewFlow:
    """Test QR review flow still works"""
    
    def test_qr_tasks_endpoint(self):
        """Test QR tasks endpoint"""
        session = requests.Session()
        login_resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        assert login_resp.status_code == 200
        
        qr_resp = session.get(f"{BASE_URL}/api/qr/tasks?status=SUBMITTED")
        assert qr_resp.status_code == 200
        tasks = qr_resp.json()
        
        assert isinstance(tasks, list)
        print(f"QR tasks endpoint: PASS - {len(tasks)} submitted tasks")


class TestDownloadStatusEndpoint:
    """Test download status endpoint"""
    
    def test_download_status_endpoint(self):
        """Test GET /api/tasks/{task_id}/download-status"""
        session = requests.Session()
        login_resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "test_6cd41769@ethara.ai",
            "password": "Tasker@123"
        })
        assert login_resp.status_code == 200
        
        # Get my tasks
        tasks_resp = session.get(f"{BASE_URL}/api/tasks/my")
        assert tasks_resp.status_code == 200
        tasks = tasks_resp.json()
        
        if not tasks:
            pytest.skip("No tasks available")
        
        task_id = tasks[0]["id"]
        
        # Test download-status endpoint
        status_resp = session.get(f"{BASE_URL}/api/tasks/{task_id}/download-status")
        assert status_resp.status_code == 200
        status_data = status_resp.json()
        
        # Verify response structure
        assert "download_status" in status_data
        assert "has_local" in status_data
        print(f"Download status endpoint: PASS - {status_data}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
