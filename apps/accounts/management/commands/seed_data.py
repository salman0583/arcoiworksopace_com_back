import datetime
from django.core.management.base import BaseCommand
from apps.accounts.models import User, Role
from apps.employees.models import Department, Employee, EmployeeStatus

class Command(BaseCommand):
    help = 'Seeds the database with initial demo data'

    def handle(self, *args, **options):
        self.stdout.write('Starting database seeding...')

        # 1. Create Departments
        departments_data = ['Administration', 'IT', 'HR', 'Finance', 'Operations', 'Sales']
        departments = {}
        for name in departments_data:
            dept, created = Department.objects.get_or_create(name=name)
            departments[name] = dept
            if created:
                self.stdout.write(self.style.SUCCESS(f'✓ Created department: {name}'))

        # 2. Create Demo Users
        users_data = [
            {'email': 'asif.hussain@arcofintech.com', 'password': 'Admin@123!', 'role': Role.SUPER_ADMIN, 'first_name': 'Asif', 'last_name': 'Hussain', 'is_staff': True, 'is_superuser': True},
            {'email': 'syedsalman0583@gmail.com', 'password': 'Admin@123!', 'role': Role.SUPER_ADMIN, 'first_name': 'Syed', 'last_name': 'Salman', 'is_staff': True, 'is_superuser': True},
            {'email': 'itadmin@arcofintech.com', 'password': 'Admin@123!', 'role': Role.IT_ADMIN, 'first_name': 'David', 'last_name': 'Kumar', 'is_staff': True, 'is_superuser': False},
            {'email': 's.salman@arcofintech.com', 'password': 'Support@123!', 'role': Role.IT_SUPPORT, 'first_name': 'Syed', 'last_name': 'Salman', 'is_staff': False, 'is_superuser': False},
            {'email': 'salmansyedofficial71@gmail.com', 'password': 'Hr@123!', 'role': Role.HR, 'first_name': 'Salman', 'last_name': 'Syed', 'is_staff': False, 'is_superuser': False},
            {'email': 'employee@arcofintech.com', 'password': 'Employee@123!', 'role': Role.EMPLOYEE, 'first_name': 'Kevin', 'last_name': 'Wilson', 'is_staff': False, 'is_superuser': False},
            {'email': 'employee2@arcofintech.com', 'password': 'Employee@123!', 'role': Role.EMPLOYEE, 'first_name': 'Robert', 'last_name': 'Williams', 'is_staff': False, 'is_superuser': False},
            {'email': 's.chen@arcofintech.com', 'password': 'Employee@123!', 'role': Role.EMPLOYEE, 'first_name': 'Sarah', 'last_name': 'Chen', 'is_staff': False, 'is_superuser': False},
            {'email': 'e.patel@arcofintech.com', 'password': 'Employee@123!', 'role': Role.EMPLOYEE, 'first_name': 'Emily', 'last_name': 'Patel', 'is_staff': False, 'is_superuser': False},
            {'email': 'm.johnson@arcofintech.com', 'password': 'Employee@123!', 'role': Role.EMPLOYEE, 'first_name': 'Marcus', 'last_name': 'Johnson', 'is_staff': False, 'is_superuser': False},
            {'email': 'j.lee@arcofintech.com', 'password': 'Employee@123!', 'role': Role.EMPLOYEE, 'first_name': 'Jennifer', 'last_name': 'Lee', 'is_staff': False, 'is_superuser': False},
            {'email': 'a.foster@arcofintech.com', 'password': 'Employee@123!', 'role': Role.EMPLOYEE, 'first_name': 'Amanda', 'last_name': 'Foster', 'is_staff': False, 'is_superuser': False},
            {'email': 's.martin@arcofintech.com', 'password': 'Employee@123!', 'role': Role.EMPLOYEE, 'first_name': 'Sophie', 'last_name': 'Martin', 'is_staff': False, 'is_superuser': False},
            {'email': 'c.davis@arcofintech.com', 'password': 'Employee@123!', 'role': Role.EMPLOYEE, 'first_name': 'Chris', 'last_name': 'Davis', 'is_staff': False, 'is_superuser': False},
            {'email': 'r.green@arcofintech.com', 'password': 'Employee@123!', 'role': Role.EMPLOYEE, 'first_name': 'Rachel', 'last_name': 'Green', 'is_staff': False, 'is_superuser': False},
        ]
        
        users = {}
        for u_data in users_data:
            email = u_data['email']
            user, created = User.objects.get_or_create(email=email, defaults={
                'first_name': u_data['first_name'],
                'last_name': u_data['last_name'],
                'role': u_data['role'],
                'is_staff': u_data['is_staff'],
                'is_superuser': u_data['is_superuser'],
            })
            if created or not user.has_usable_password():
                user.set_password(u_data['password'])
                user.is_staff = u_data['is_staff']
                user.is_superuser = u_data['is_superuser']
                user.save()
                self.stdout.write(self.style.SUCCESS(f'✓ Created user: {email}'))
            users[email] = user

        # 3. Create Employees
        employees_data = [
            {'emp_id': '10001', 'name': 'Asif Hussain', 'title': 'Chief Executive Officer (CEO)', 'dept': 'Administration', 'email': 'asif.hussain@arcofintech.com', 'manager': None, 'user_email': 'asif.hussain@arcofintech.com'},
            {'emp_id': 'EMP001', 'name': 'Syed Salman', 'title': 'Administrator / Super Admin', 'dept': 'Administration', 'email': 'syedsalman0583@gmail.com', 'manager': None, 'user_email': 'syedsalman0583@gmail.com'},
            {'emp_id': 'EMP002', 'name': 'Sarah Chen', 'title': 'Chief Technology Officer', 'dept': 'IT', 'email': 's.chen@arcofintech.com', 'manager': 'EMP001', 'user_email': 's.chen@arcofintech.com'},
            {'emp_id': 'EMP003', 'name': 'Salman Syed', 'title': 'HR Director', 'dept': 'HR', 'email': 'salmansyedofficial71@gmail.com', 'manager': 'EMP001', 'user_email': 'salmansyedofficial71@gmail.com'},
            {'emp_id': 'EMP004', 'name': 'Emily Patel', 'title': 'Finance Director', 'dept': 'Finance', 'email': 'e.patel@arcofintech.com', 'manager': 'EMP001', 'user_email': 'e.patel@arcofintech.com'},
            {'emp_id': 'EMP005', 'name': 'David Kumar', 'title': 'IT Administrator', 'dept': 'IT', 'email': 'itadmin@arcofintech.com', 'manager': 'EMP002', 'user_email': 'itadmin@arcofintech.com'},
            {'emp_id': 'EMP006', 'name': 'Syed Salman', 'title': 'IT Support Specialist', 'dept': 'IT', 'email': 's.salman@arcofintech.com', 'manager': 'EMP002', 'user_email': 's.salman@arcofintech.com'},
            {'emp_id': 'EMP007', 'name': 'Robert Williams', 'title': 'Senior Software Engineer', 'dept': 'IT', 'email': 'employee2@arcofintech.com', 'manager': 'EMP002', 'user_email': 'employee2@arcofintech.com'},
            {'emp_id': 'EMP008', 'name': 'Jennifer Lee', 'title': 'HR Specialist', 'dept': 'HR', 'email': 'j.lee@arcofintech.com', 'manager': 'EMP003', 'user_email': 'j.lee@arcofintech.com'},
            {'emp_id': 'EMP009', 'name': 'Marcus Johnson', 'title': 'Financial Analyst', 'dept': 'Finance', 'email': 'm.johnson@arcofintech.com', 'manager': 'EMP004', 'user_email': 'm.johnson@arcofintech.com'},
            {'emp_id': 'EMP010', 'name': 'Amanda Foster', 'title': 'Operations Manager', 'dept': 'Operations', 'email': 'a.foster@arcofintech.com', 'manager': 'EMP001', 'user_email': 'a.foster@arcofintech.com'},
            {'emp_id': 'EMP011', 'name': 'Chris Davis', 'title': 'Sales Manager', 'dept': 'Sales', 'email': 'c.davis@arcofintech.com', 'manager': 'EMP001', 'user_email': 'c.davis@arcofintech.com'},
            {'emp_id': 'EMP012', 'name': 'Rachel Green', 'title': 'Account Executive', 'dept': 'Sales', 'email': 'r.green@arcofintech.com', 'manager': 'EMP011', 'user_email': 'r.green@arcofintech.com'},
            {'emp_id': 'EMP014', 'name': 'Sophie Martin', 'title': 'Operations Coordinator', 'dept': 'Operations', 'email': 's.martin@arcofintech.com', 'manager': 'EMP010', 'user_email': 's.martin@arcofintech.com'},
            {'emp_id': 'EMP015', 'name': 'Kevin Wilson', 'title': 'Junior Developer', 'dept': 'IT', 'email': 'employee@arcofintech.com', 'manager': 'EMP002', 'user_email': 'employee@arcofintech.com'},
        ]
        
        created_employees = {}
        for i, emp_data in enumerate(employees_data):
            join_date = datetime.date(2022 + (i % 3), (i % 12) + 1, (i % 28) + 1)
            user_obj = users.get(emp_data.get('user_email'))
                
            emp = Employee.objects.filter(email=emp_data['email']).first()
            if not emp:
                emp = Employee.objects.filter(employee_id=emp_data['emp_id']).first()

            if emp:
                emp.employee_id = emp_data['emp_id']
                emp.full_name = emp_data['name']
                emp.email = emp_data['email']
                emp.job_title = emp_data['title']
                emp.department = departments[emp_data['dept']]
                if user_obj:
                    emp.user = user_obj
                emp.save()
            else:
                emp = Employee.objects.create(
                    employee_id=emp_data['emp_id'],
                    full_name=emp_data['name'],
                    email=emp_data['email'],
                    department=departments[emp_data['dept']],
                    job_title=emp_data['title'],
                    location='Dubai, UAE',
                    joining_date=join_date,
                    status=EmployeeStatus.ACTIVE,
                    user=user_obj
                )
                self.stdout.write(self.style.SUCCESS(f'✓ Created employee: {emp_data["name"]}'))
            created_employees[emp_data['emp_id']] = emp
                
        # Now set the managers
        for emp_data in employees_data:
            if emp_data['manager'] and emp_data['manager'] in created_employees:
                emp = created_employees[emp_data['emp_id']]
                manager = created_employees[emp_data['manager']]
                
                if emp.manager != manager:
                    emp.manager = manager
                    emp.save()
                    self.stdout.write(self.style.SUCCESS(f'✓ Set manager for: {emp_data["name"]}'))

        self.stdout.write(self.style.SUCCESS('Database seeding completed successfully!'))
