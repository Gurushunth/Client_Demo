"""Word lists for the fake people. Organisation names are invented."""

FEMALE = """Aarthi Abinaya Aishwarya Akshaya Amudha Anitha Anjali Anupama Aparna Archana Bhavani Bhuvana
Chandrika Charulatha Deepa Deepika Devika Dhanalakshmi Divya Durga Gayathri Geetha Hamsini Harini Hema
Indhumathi Ishwarya Janani Jayanthi Jeevitha Kalaiselvi Kalpana Kamala Kanimozhi Kaveri Kavitha Keerthana
Kiruthika Kousalya Lakshmi Lavanya Madhumitha Mahalakshmi Malathi Meena Meenakshi Mythili Nandhini Nithya
Oviya Padma Pavithra Pooja Poornima Preethi Priya Priyanka Radha Rajeswari Ramya Ranjani Revathi Roshini
Sahana Sandhya Sangeetha Saranya Saraswathi Sathya Shalini Shanthi Shobana Shruthi Sindhu Sneha Soundarya
Sowmya Srinidhi Subashini Sudha Sujatha Sumathi Swathi Tamilselvi Thenmozhi Uma Vaishnavi Vanitha Vasanthi
Vidhya Vijayalakshmi Yamuna Yazhini Ayesha Fathima Nasreen Rukhsana Catherine Jennifer Mary Sharon""".split()

MALE = """Aakash Abhishek Adithya Ajith Anand Anbarasan Aravind Arjun Arun Ashwin Balaji Balamurugan Bharath
Chandrasekar Cheran Dhanush Dinesh Elango Ezhil Ganesh Gokul Gopinath Gowtham Guhan Hari Harish Hemanth
Ilango Jagadeesh Jayakumar Jeeva Kannan Karthik Kathiravan Kavin Keerthivasan Kishore Krishnan Kumaran
Lokesh Madhan Mahesh Manikandan Manoj Mohan Mugilan Mukesh Muthukumar Nandakumar Naveen Nirmal Nithin
Palanisamy Parthiban Pradeep Prakash Pranav Prasanth Praveen Raghavan Rajesh Rajkumar Ramesh Ranjith
Ravichandran Rohith Sabari Sakthivel Sanjay Santhosh Saravanan Sathish Selvakumar Senthil Shankar Sivakumar
Sridhar Srinivasan Sudharsan Sundar Suresh Surya Tamilarasan Tharun Thirumalai Udhaya Vasanth Venkatesh
Vetrivel Vignesh Vijay Vikram Vinoth Vishal Yogesh Yuvaraj Imran Mohammed Rizwan Antony Daniel Joseph""".split()

SURNAMES = """Annamalai Arumugam Arunachalam Balakrishnan Balasubramanian Chandran Chettiar Chinnasamy
Devarajan Dhandapani Duraisamy Easwaran Elangovan Ganesan Gopalakrishnan Govindaraj Gunasekaran Iyer Iyengar
Jagannathan Jayaraman Kandasamy Karunanidhi Kesavan Krishnamoorthy Kumar Kumarasamy Kuppusamy Loganathan
Madhavan Manickam Mariappan Marimuthu Menon Mohanraj Moorthy Murugan Murugesan Muthusamy Nachimuthu Nagarajan
Nair Natarajan Nataraj Padmanabhan Pandian Paramasivam Periyasamy Perumal Pillai Ponnusamy Purushothaman
Radhakrishnan Raghunathan Rajagopal Rajan Rajasekaran Rajendran Ramachandran Ramakrishnan Ramalingam Raman
Ramanathan Ramasamy Rangaraj Rangasamy Reddy Sadasivam Sampath Saminathan Sankaran Selvam Selvaraj Seshadri
Shanmugam Sharma Shetty Sivaraman Somasundaram Soundararajan Sreenivasan Subbaiah Subramaniam Subramanian
Sundaram Sundararajan Swaminathan Thangaraj Thangavel Thiyagarajan Vadivel Vaidyanathan Varadharajan Varma
Vasudevan Veerasamy Velmurugan Velusamy Venkataraman Venkatesan Viswanathan Khan Rahman Fernandes Thomas
Abraham Mathew Verma Gupta Patel Rao Hegde Naidu Das Mishra""".split()

CITIES = [
    ("Coimbatore", 40), ("Tiruppur", 14), ("Pollachi", 9), ("Mettupalayam", 7), ("Erode", 8),
    ("Salem", 5), ("Karur", 3), ("Palani", 3), ("Udumalpet", 4), ("Valparai", 2), ("Ooty", 3),
    ("Chennai", 1), ("Madurai", 1),
]
AREAS = """Gandhipuram Peelamedu Saravanampatti Singanallur Vadavalli Kuniyamuthur Ramanathapuram Ganapathy
Thudiyalur Kalapatti Sulur Podanur Ukkadam Selvapuram Kovaipudur Lakshmi_Nagar Anna_Nagar Nehru_Street
Bharathi_Colony Temple_Road Market_Road Station_Road Lake_View Mill_Road Garden_Layout""".split()

SCHOOL_WORDS = """Greenfield Riverside Sunrise Hillview Lotus Banyan Silver_Oak Morning_Star Blue_Bell
Kingfisher Rainbow Heritage Maple Cauvery Neelam Pioneer Vidya_Vanam Little_Flower Orchid Palm_Grove Crescent
Saffron Cedar Mayflower Everest Coral Tulip Harmony Horizon Aspire""".split()
COLLEGE_WORDS = """Noyyal Kongu_Valley Siruvani Anaimalai Marudham Western_Ghats Bharathi_Hills Amaravathi
Thendral Velliangiri Nilgiri_Foothills Kurinji Mullai Vaigai""".split()
UNIVERSITY_WORDS = "Kovai_Metropolitan Southern_Plateau Palghat_Gap".split()
IT_WORDS = """Bytecove Nimbusleaf Codeharbor Pixelmint Quantaloom Stackriver Cloudkolam Datavaigai Logicpalm
Softmarudam Devthendral Netkurinji""".split()
INDUSTRY_WORDS = """Kovai_Precision_Pumps Everspin_Textiles Trident_Castings Sakthi_Motors_Demo Greenloom_Mills
Zenith_Valves Orion_Bearings Marudham_Foods Bluewave_Compressors Peak_Wind_Components Cotton_Trail_Spinning
Unity_Fasteners Novaform_Plastics Rapid_Gears""".split()
LOGISTICS_WORDS = """Swiftcart_Movers Ghat_Road_Carriers Milestone_Freight Redline_Cargo Kongu_Express_Lines
Parcelhive Northstar_Haulage Bluevan_Couriers Coldchain_South Longhaul_Partners""".split()

# code, name, share of the organisation's people
DEPARTMENTS = {
    "school": [("PRIM", "Primary", 34), ("MID", "Middle", 26), ("SEC", "Secondary", 20),
               ("HSEC", "Higher Secondary", 16), ("ADMIN", "Administration", 4)],
    "college": [("CSE", "Computer Science and Engineering", 24), ("IT", "Information Technology", 14),
                ("ECE", "Electronics and Communication", 18), ("EEE", "Electrical and Electronics", 11),
                ("MECH", "Mechanical Engineering", 14), ("CIVIL", "Civil Engineering", 9),
                ("MBA", "Management Studies", 7), ("ADMIN", "Administration", 3)],
    "university": [("CSE", "Computer Science and Engineering", 20), ("DS", "Data Science", 14),
                   ("COMM", "Commerce", 16), ("MATH", "Mathematics", 9), ("PHY", "Physics", 8),
                   ("BIO", "Biotechnology", 11), ("LAW", "Law", 9), ("MBA", "Management Studies", 10),
                   ("ADMIN", "Administration", 3)],
    "it_company": [("ENGG", "Software Engineering", 42), ("QA", "Quality Assurance", 14),
                   ("CLOUD", "Cloud and DevOps", 13), ("DATA", "Data and Analytics", 13),
                   ("SALES", "Sales", 9), ("HR", "Human Resources", 5), ("ADMIN", "Administration", 4)],
    "industry": [("PROD", "Production", 45), ("MAINT", "Maintenance", 15), ("QC", "Quality Control", 13),
                 ("STORES", "Stores and Dispatch", 14), ("SAFETY", "Safety", 5),
                 ("HR", "Human Resources", 4), ("ADMIN", "Administration", 4)],
    "logistics": [("FLEET", "Fleet Operations", 48), ("WH", "Warehouse", 26), ("DISP", "Dispatch", 14),
                  ("CUST", "Customer Support", 6), ("HR", "Human Resources", 3),
                  ("ADMIN", "Administration", 3)],
}

SKILLS = {
    "tech": ["Python", "Java", "React", "SQL", "Machine Learning", "AWS", "Docker", "C++", "Data Analysis",
             "Cyber Security", "UI Design", "Node.js", "Power BI", "Testing", "Kubernetes"],
    "engineering": ["AutoCAD", "SolidWorks", "MATLAB", "PLC", "Embedded C", "IoT", "Welding", "CNC",
                    "Quality Audit", "Robotics", "Circuit Design", "Lean Manufacturing"],
    "general": ["Communication", "Excel", "Accounting", "Public Speaking", "Leadership", "Negotiation",
                "Report Writing", "Tally", "Event Planning", "Customer Service"],
}
DEPT_SKILLS = {c: "tech" for c in ("CSE", "IT", "DS", "ENGG", "QA", "CLOUD", "DATA")} | {
    c: "engineering" for c in ("ECE", "EEE", "MECH", "CIVIL", "PROD", "MAINT", "QC", "SAFETY", "PHY")}

DESIGNATIONS = {
    "faculty": [("Teacher", 0), ("Senior Teacher", 6), ("Head of Department", 14)],
    "professor": [("Assistant Professor", 0), ("Associate Professor", 8), ("Professor", 15)],
    "ENGG": [("Software Engineer", 0), ("Senior Software Engineer", 4), ("Engineering Manager", 10)],
    "QA": [("Test Engineer", 0), ("Senior Test Engineer", 4), ("QA Lead", 9)],
    "CLOUD": [("Cloud Engineer", 0), ("Senior DevOps Engineer", 5), ("Cloud Architect", 11)],
    "DATA": [("Data Analyst", 0), ("Data Engineer", 3), ("Lead Data Scientist", 9)],
    "SALES": [("Sales Executive", 0), ("Account Manager", 5), ("Sales Head", 12)],
    "HR": [("HR Executive", 0), ("HR Business Partner", 5), ("HR Manager", 11)],
    "PROD": [("Machine Operator", 0), ("Shift Supervisor", 6), ("Production Manager", 14)],
    "MAINT": [("Maintenance Technician", 0), ("Senior Technician", 6), ("Maintenance Manager", 14)],
    "QC": [("Quality Inspector", 0), ("Senior Inspector", 6), ("Quality Manager", 13)],
    "STORES": [("Stores Assistant", 0), ("Stores Officer", 5), ("Stores Manager", 12)],
    "SAFETY": [("Safety Officer", 0), ("Senior Safety Officer", 7), ("Safety Manager", 14)],
    "FLEET": [("Fleet Coordinator", 0), ("Fleet Supervisor", 6), ("Fleet Manager", 13)],
    "WH": [("Warehouse Associate", 0), ("Inventory Controller", 5), ("Warehouse Manager", 12)],
    "DISP": [("Dispatch Clerk", 0), ("Dispatch Planner", 5), ("Dispatch Manager", 12)],
    "CUST": [("Support Agent", 0), ("Senior Support Agent", 4), ("Support Manager", 10)],
    "staff": [("Office Assistant", 0), ("Accountant", 4), ("Administrative Officer", 10)],
}

EVENTS = {
    "hackathon": (["Smart District Hackathon", "Code for Kovai", "Green Energy Hackathon", "HealthTech Hack",
                   "AgriTech Challenge", "Open Data Hackathon"],
                  ["Winner", "Runner-up", "Finalist", "Participated", "Participated", "Participated"]),
    "internship": (["Web Development Internship", "Data Analytics Internship", "Embedded Systems Internship",
                    "Manufacturing Internship", "Marketing Internship", "Finance Internship"],
                   ["Completed", "Completed", "Completed with offer", "In progress"]),
    "certification": (["Python Programming", "Cloud Foundations", "Digital Marketing Basics",
                       "Six Sigma Yellow Belt", "Data Analysis with SQL", "Workplace Safety Level 1",
                       "Spoken English B2", "Financial Accounting"],
                      ["Passed", "Passed", "Passed with distinction", "Not cleared"]),
    "training": (["Fire Safety Training", "Defensive Driving", "First Aid Training", "Leadership Essentials",
                  "New Teacher Induction", "Machine Handling Training", "POSH Awareness"],
                 ["Completed", "Completed", "Completed", "Absent"]),
    "workshop": (["Robotics Workshop", "Design Thinking Workshop", "Public Speaking Workshop",
                  "Career Guidance Workshop", "Classroom Technology Workshop"],
                 ["Attended", "Attended", "Attended", "Best project"]),
    "competition": (["District Science Fair", "Inter-School Quiz", "Mathematics Olympiad", "Sports Day 100m",
                     "Essay Competition", "Coding Contest"],
                    ["First place", "Second place", "Third place", "Participated", "Participated"]),
}
