"""Autonomy module package initialization. Exposes all Version 2 agents and supervisor loops."""
from src.autonomy.memory import CognitiveMemory
from src.autonomy.testing import AutonomyVerifier
from src.autonomy.healing import SelfHealingEngine
from src.autonomy.plugins import PluginManager, PluginBase, PluginBase as BasePlugin
from src.autonomy.learning import LearningSystem
from src.autonomy.profiler import ProfilerEngine
from src.autonomy.benchmarking import BenchmarkEngine
from src.autonomy.planner import PlannerAgent
from src.autonomy.architecture import ArchitectureAgent
from src.autonomy.developer import DeveloperAgent
from src.autonomy.reviewer import ReviewerAgent
from src.autonomy.debugger import DebuggerAgent
from src.autonomy.security import SecurityEngine
from src.autonomy.roadmap import RoadmapManager
from src.autonomy.documentation import DocumentationEngine
from src.autonomy.innovation import InnovationEngine
from src.autonomy.dashboard import CognitiveDashboard
from src.autonomy.supervisor import CognitiveSupervisor
