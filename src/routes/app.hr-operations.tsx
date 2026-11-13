import { useMemo, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, CalendarDays, Clock3, Plus, RefreshCw, UserRound, UserX } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { EmptyNotice, PageHero, Section } from "@/components/site/blocks";
import { apiRequest, describeApiError, getAccessToken } from "@/lib/api";
import { pageHead } from "@/lib/site";

type Employee = { id:number; branch_id:string|null; employee_number:string; first_name:string; last_name:string; full_name?:string; email:string; phone:string; department:string; job_title:string; employment_type:string; hire_date:string; base_salary:string; currency:string; employment_status:string; termination_date?:string|null };
type Leave = { id:number; employee_id:number; leave_type:string; start_date:string; end_date:string; days:string; reason:string; status:string; decision_note?:string };
type Attendance = { id:number; employee_id:number; branch_id:string|null; work_date:string; clock_in:string; clock_out:string; break_minutes:number; scheduled_minutes:number; worked_minutes:number; overtime_minutes:number; status:string; decision_note?:string };

export const Route = createFileRoute("/app/hr-operations")({
  head: () => pageHead({ title:"HR operations", description:"Employee lifecycle, leave requests and attendance workflows.", path:"/app/hr-operations", noindex:true }),
  component: HrOperations,
});

function HrOperations() {
  const token=getAccessToken();
  const qc=useQueryClient();
  const [showEmployee,setShowEmployee]=useState(false);
  const [showLeave,setShowLeave]=useState(false);
  const [showAttendance,setShowAttendance]=useState(false);
  const [selectedEmployee,setSelectedEmployee]=useState("");
  const [employeeNumber,setEmployeeNumber]=useState("");
  const [firstName,setFirstName]=useState("");
  const [lastName,setLastName]=useState("");
  const [email,setEmail]=useState("");
  const [phone,setPhone]=useState("");
  const [department,setDepartment]=useState("");
  const [jobTitle,setJobTitle]=useState("");
  const [employmentType,setEmploymentType]=useState("permanent");
  const [hireDate,setHireDate]=useState(new Date().toISOString().slice(0,10));
  const [salary,setSalary]=useState("");
  const [currency,setCurrency]=useState("KES");
  const [branchId,setBranchId]=useState("");
  const [leaveType,setLeaveType]=useState("annual");
  const [leaveStart,setLeaveStart]=useState("");
  const [leaveEnd,setLeaveEnd]=useState("");
  const [leaveDays,setLeaveDays]=useState("");
  const [leaveReason,setLeaveReason]=useState("");
  const [workDate,setWorkDate]=useState(new Date().toISOString().slice(0,10));
  const [clockIn,setClockIn]=useState("08:00");
  const [clockOut,setClockOut]=useState("17:00");
  const [breakMinutes,setBreakMinutes]=useState("60");
  const [scheduledMinutes,setScheduledMinutes]=useState("480");
  const [decisionNotes,setDecisionNotes]=useState<Record<string,string>>({});
  const [termination,setTermination]=useState<{employee:Employee;date:string;reason:string}|null>(null);
  const [busy,setBusy]=useState(false);

  const employeesQ=useQuery({queryKey:["hr-employees"],queryFn:()=>apiRequest<Employee[]>("/hr/employees"),enabled:!!token,retry:false});
  const leaveQ=useQuery({queryKey:["hr-leave-requests"],queryFn:()=>apiRequest<Leave[]>("/hr/leave-requests"),enabled:!!token,retry:false});
  const attendanceQ=useQuery({queryKey:["hr-attendance"],queryFn:()=>apiRequest<Attendance[]>("/hr/attendance"),enabled:!!token,retry:false});
  const employees=employeesQ.data??[];
  const activeEmployees=useMemo(()=>employees.filter(x=>x.employment_status==="active"),[employees]);

  async function refresh() {
    await Promise.all([
      qc.invalidateQueries({queryKey:["hr-employees"]}),
      qc.invalidateQueries({queryKey:["hr-leave-requests"]}),
      qc.invalidateQueries({queryKey:["hr-attendance"]}),
      qc.invalidateQueries({queryKey:["workspace-module"]}),
    ]);
  }
  async function createEmployee(event:React.FormEvent<HTMLFormElement>) {
    event.preventDefault();setBusy(true);
    try {
      await apiRequest("/hr/employees",{method:"POST",body:{
        branch_id:branchId.trim()||null,employee_number:employeeNumber.trim(),first_name:firstName.trim(),last_name:lastName.trim(),
        email:email.trim(),phone:phone.trim(),department:department.trim(),job_title:jobTitle.trim(),employment_type:employmentType,
        hire_date:hireDate,base_salary:Number(salary),currency,
      }});
      toast.success("Employee record created");setShowEmployee(false);setEmployeeNumber("");setFirstName("");setLastName("");setEmail("");setPhone("");setDepartment("");setJobTitle("");setSalary("");setBranchId("");await refresh();
    } catch(error){toast.error(describeApiError(error));}finally{setBusy(false);}
  }
  async function requestLeave(event:React.FormEvent<HTMLFormElement>) {
    event.preventDefault();if(!selectedEmployee)return;setBusy(true);
    try {
      await apiRequest(`/hr/employees/${selectedEmployee}/leave`,{method:"POST",body:{leave_type:leaveType,start_date:leaveStart,end_date:leaveEnd,days:Number(leaveDays),reason:leaveReason.trim()}});
      toast.success("Leave request submitted for review");setShowLeave(false);setLeaveStart("");setLeaveEnd("");setLeaveDays("");setLeaveReason("");await refresh();
    } catch(error){toast.error(describeApiError(error));}finally{setBusy(false);}
  }
  async function submitAttendance(event:React.FormEvent<HTMLFormElement>) {
    event.preventDefault();if(!selectedEmployee)return;setBusy(true);
    try {
      const clockInAt=new Date(`${workDate}T${clockIn}:00`);
      const clockOutAt=new Date(`${workDate}T${clockOut}:00`);
      await apiRequest("/hr/attendance",{method:"POST",body:{
        employee_id:Number(selectedEmployee),work_date:workDate,clock_in:clockInAt.toISOString(),clock_out:clockOutAt.toISOString(),
        break_minutes:Number(breakMinutes),scheduled_minutes:Number(scheduledMinutes),idempotency_key:`hr-attendance-${crypto.randomUUID()}`,
      }});
      toast.success("Attendance submitted for independent approval");setShowAttendance(false);await refresh();
    } catch(error){toast.error(describeApiError(error));}finally{setBusy(false);}
  }
  async function decide(kind:"leave"|"attendance",id:number,decision:"approved"|"rejected") {
    setBusy(true);
    try {
      await apiRequest(`/hr/${kind==="leave"?"leave-requests":"attendance"}/${id}/decision`,{method:"POST",body:{decision,note:decisionNotes[`${kind}:${id}`]??""}});
      toast.success(`${kind==="leave"?"Leave":"Attendance"} ${decision}`);await refresh();
    } catch(error){toast.error(describeApiError(error));}finally{setBusy(false);}
  }
  async function changeStatus() {
    if(!termination)return;setBusy(true);
    try {
      await apiRequest(`/hr/employees/${termination.employee.id}/employment-status`,{method:"POST",body:{status:"terminated",termination_date:termination.date,reason:termination.reason.trim()}});
      toast.success("Employment status updated");setTermination(null);await refresh();
    } catch(error){toast.error(describeApiError(error));}finally{setBusy(false);}
  }

  if(!token)return <SiteLayout><Section><EmptyNotice title="Sign in required" body="HR operations require an authenticated organization member." action={<Link to="/login" className="text-primary underline">Sign in</Link>}/></Section></SiteLayout>;
  const loadError=employeesQ.error||leaveQ.error||attendanceQ.error;
  return <SiteLayout>
    <PageHero eyebrow="People operations" title="HR operations" intro="Manage employee records, employment status, leave requests and attendance using OneCore's role-checked HR APIs.">
      <Link to="/app" className="inline-flex items-center gap-2 text-sm font-semibold text-primary-foreground underline"><ArrowLeft className="size-4"/> Back to workspace</Link>
    </PageHero>
    <Section><div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3"><p className="text-sm text-muted-foreground">Employee and leave administration requires an authorized HR role. Attendance and leave approvals enforce separation of duties on the server.</p><Button variant="outline" onClick={()=>void refresh()}><RefreshCw className="mr-2 size-4"/> Refresh</Button></div>
      {loadError&&<p role="alert" className="rounded-lg border border-destructive/30 p-3 text-sm text-destructive">{describeApiError(loadError)}</p>}
      <div className="grid gap-3 sm:grid-cols-3"><Metric label="Employees" value={employees.length}/><Metric label="Active employees" value={activeEmployees.length}/><Metric label="Pending leave" value={(leaveQ.data??[]).filter(x=>x.status==="pending").length}/></div>
      <div className="flex flex-wrap gap-2"><Button onClick={()=>setShowEmployee(!showEmployee)}><Plus className="mr-2 size-4"/> Add employee</Button><Button variant="outline" onClick={()=>{setShowLeave(!showLeave);setShowAttendance(false);}}><CalendarDays className="mr-2 size-4"/> Request leave</Button><Button variant="outline" onClick={()=>{setShowAttendance(!showAttendance);setShowLeave(false);}}><Clock3 className="mr-2 size-4"/> Submit attendance</Button></div>
      {showEmployee&&<form onSubmit={createEmployee} className="grid gap-3 rounded-xl border bg-card p-5 md:grid-cols-3"><h2 className="font-semibold md:col-span-3">New employee</h2>
        <Field label="Employee number"><input required value={employeeNumber} onChange={e=>setEmployeeNumber(e.target.value)} className={inputClass}/></Field>
        <Field label="First name"><input required value={firstName} onChange={e=>setFirstName(e.target.value)} className={inputClass}/></Field>
        <Field label="Last name"><input required value={lastName} onChange={e=>setLastName(e.target.value)} className={inputClass}/></Field>
        <Field label="Email"><input type="email" value={email} onChange={e=>setEmail(e.target.value)} className={inputClass}/></Field>
        <Field label="Phone"><input value={phone} onChange={e=>setPhone(e.target.value)} className={inputClass}/></Field>
        <Field label="Department"><input value={department} onChange={e=>setDepartment(e.target.value)} className={inputClass}/></Field>
        <Field label="Job title"><input value={jobTitle} onChange={e=>setJobTitle(e.target.value)} className={inputClass}/></Field>
        <Field label="Employment type"><select value={employmentType} onChange={e=>setEmploymentType(e.target.value)} className={inputClass}><option value="permanent">Permanent</option><option value="contract">Contract</option><option value="casual">Casual</option><option value="intern">Intern</option></select></Field>
        <Field label="Hire date"><input required type="date" value={hireDate} onChange={e=>setHireDate(e.target.value)} className={inputClass}/></Field>
        <Field label="Base salary"><input required type="number" min="0.01" step="0.01" value={salary} onChange={e=>setSalary(e.target.value)} className={inputClass}/></Field>
        <Field label="Currency"><select value={currency} onChange={e=>setCurrency(e.target.value)} className={inputClass}><option>KES</option><option>USD</option><option>EUR</option><option>GBP</option></select></Field>
        <Field label="Branch ID (optional)"><input value={branchId} onChange={e=>setBranchId(e.target.value)} placeholder="Leave blank for organization-wide" className={inputClass}/></Field>
        <div className="flex gap-2 md:col-span-3"><Button disabled={busy}>Save employee</Button><Button type="button" variant="outline" onClick={()=>setShowEmployee(false)}>Cancel</Button></div>
      </form>}
      {showLeave&&<form onSubmit={requestLeave} className="grid gap-3 rounded-xl border bg-card p-5 md:grid-cols-3"><h2 className="font-semibold md:col-span-3">New leave request</h2>
        <Field label="Employee"><select required value={selectedEmployee} onChange={e=>setSelectedEmployee(e.target.value)} className={inputClass}><option value="">Select active employee</option>{activeEmployees.map(x=><option key={x.id} value={x.id}>{x.employee_number} · {x.first_name} {x.last_name}</option>)}</select></Field>
        <Field label="Leave type"><select value={leaveType} onChange={e=>setLeaveType(e.target.value)} className={inputClass}><option value="annual">Annual</option><option value="sick">Sick</option><option value="maternity">Maternity</option><option value="paternity">Paternity</option><option value="compassionate">Compassionate</option><option value="unpaid">Unpaid</option><option value="other">Other</option></select></Field>
        <Field label="Days"><input required type="number" min="0.01" max="366" step="0.01" value={leaveDays} onChange={e=>setLeaveDays(e.target.value)} className={inputClass}/></Field>
        <Field label="Start date"><input required type="date" value={leaveStart} onChange={e=>setLeaveStart(e.target.value)} className={inputClass}/></Field>
        <Field label="End date"><input required type="date" value={leaveEnd} onChange={e=>setLeaveEnd(e.target.value)} className={inputClass}/></Field>
        <Field label="Reason"><input value={leaveReason} onChange={e=>setLeaveReason(e.target.value)} className={inputClass}/></Field>
        <div className="flex gap-2 md:col-span-3"><Button disabled={busy||!selectedEmployee}>Submit request</Button><Button type="button" variant="outline" onClick={()=>setShowLeave(false)}>Cancel</Button></div>
      </form>}
      {showAttendance&&<form onSubmit={submitAttendance} className="grid gap-3 rounded-xl border bg-card p-5 md:grid-cols-3"><h2 className="font-semibold md:col-span-3">Submit attendance record</h2>
        <Field label="Employee"><select required value={selectedEmployee} onChange={e=>setSelectedEmployee(e.target.value)} className={inputClass}><option value="">Select active employee</option>{activeEmployees.map(x=><option key={x.id} value={x.id}>{x.employee_number} · {x.first_name} {x.last_name}</option>)}</select></Field>
        <Field label="Work date"><input required type="date" value={workDate} onChange={e=>setWorkDate(e.target.value)} className={inputClass}/></Field>
        <Field label="Clock in"><input required type="time" value={clockIn} onChange={e=>setClockIn(e.target.value)} className={inputClass}/></Field>
        <Field label="Clock out"><input required type="time" value={clockOut} onChange={e=>setClockOut(e.target.value)} className={inputClass}/></Field>
        <Field label="Break minutes"><input type="number" min="0" max="720" value={breakMinutes} onChange={e=>setBreakMinutes(e.target.value)} className={inputClass}/></Field>
        <Field label="Scheduled minutes"><input type="number" min="1" max="1440" value={scheduledMinutes} onChange={e=>setScheduledMinutes(e.target.value)} className={inputClass}/></Field>
        <div className="flex gap-2 md:col-span-3"><Button disabled={busy||!selectedEmployee}>Submit for approval</Button><Button type="button" variant="outline" onClick={()=>setShowAttendance(false)}>Cancel</Button></div>
        <p className="text-xs text-muted-foreground md:col-span-3">Times are interpreted in the device's local timezone and submitted with explicit UTC offsets. One record per employee per work date is enforced by the API.</p>
      </form>}
      <div className="rounded-xl border bg-card p-5"><h2 className="flex items-center gap-2 font-semibold"><UserRound className="size-4"/> Employee register</h2>{employeesQ.isPending?<Loading/>:employees.length===0?<EmptyNotice title="No employees" body="The employee API returned no records for this organization."/>:<div className="mt-3 overflow-x-auto"><table className="w-full min-w-[850px] text-left text-sm"><thead><tr className="border-b text-muted-foreground">{["Employee","Department","Employment","Salary","Hire date","Status","Action"].map(x=><th key={x} className="py-2 pr-3">{x}</th>)}</tr></thead><tbody>{employees.map(x=><tr key={x.id} className="border-b last:border-0"><td className="py-3 pr-3"><b>{x.first_name} {x.last_name}</b><p className="text-xs text-muted-foreground">{x.employee_number} · {x.email||"No email"}</p></td><td>{x.department||"—"}</td><td className="capitalize">{x.employment_type}</td><td>{x.currency} {x.base_salary}</td><td>{x.hire_date}</td><td className="capitalize">{x.employment_status}</td><td>{x.employment_status==="active"&&<Button size="sm" variant="outline" onClick={()=>setTermination({employee:x,date:new Date().toISOString().slice(0,10),reason:""})}><UserX className="mr-1 size-3"/> Terminate</Button>}</td></tr>)}</tbody></table></div>}</div>
      {termination&&<div className="rounded-xl border border-destructive/30 bg-card p-5"><h2 className="font-semibold">Terminate {termination.employee.first_name} {termination.employee.last_name}</h2><p className="mt-1 text-sm text-muted-foreground">This is a permanent employment status transition and cannot be reversed through this API.</p><div className="mt-3 grid gap-3 sm:grid-cols-2"><Field label="Termination date"><input type="date" required min={termination.employee.hire_date} value={termination.date} onChange={e=>setTermination(v=>v?{...v,date:e.target.value}:v)} className={inputClass}/></Field><Field label="Reason (minimum 3 characters)"><input required minLength={3} value={termination.reason} onChange={e=>setTermination(v=>v?{...v,reason:e.target.value}:v)} className={inputClass}/></Field></div><div className="mt-3 flex gap-2"><Button variant="destructive" disabled={busy||termination.reason.trim().length<3} onClick={()=>void changeStatus()}>Confirm termination</Button><Button variant="outline" onClick={()=>setTermination(null)}>Cancel</Button></div></div>}
      <div className="grid gap-5 xl:grid-cols-2">
        <div className="rounded-xl border bg-card p-5"><h2 className="font-semibold">Leave requests</h2>{leaveQ.isPending?<Loading/>:(leaveQ.data??[]).length===0?<p className="mt-3 text-sm text-muted-foreground">No leave requests returned.</p>:<div className="mt-3 space-y-3">{(leaveQ.data??[]).map(x=><div key={x.id} className="rounded-lg bg-muted/40 p-3"><div className="flex flex-wrap justify-between gap-2 text-sm"><b>Employee #{x.employee_id} · {x.leave_type}</b><span className="capitalize">{x.status}</span></div><p className="mt-1 text-xs text-muted-foreground">{x.start_date} to {x.end_date} · {x.days} days</p>{x.reason&&<p className="mt-1 text-sm">{x.reason}</p>}{x.status==="pending"&&<div className="mt-2 grid gap-2 sm:grid-cols-[1fr_auto_auto]"><input aria-label={`Decision note for leave ${x.id}`} value={decisionNotes[`leave:${x.id}`]??""} onChange={e=>setDecisionNotes(v=>({...v,[`leave:${x.id}`]:e.target.value}))} placeholder="Decision note" className={inputClass}/><Button size="sm" disabled={busy} onClick={()=>void decide("leave",x.id,"approved")}>Approve</Button><Button size="sm" variant="outline" disabled={busy} onClick={()=>void decide("leave",x.id,"rejected")}>Reject</Button></div>}</div>)}</div>}</div>
        <div className="rounded-xl border bg-card p-5"><h2 className="font-semibold">Attendance submissions</h2>{attendanceQ.isPending?<Loading/>:(attendanceQ.data??[]).length===0?<p className="mt-3 text-sm text-muted-foreground">No attendance records returned.</p>:<div className="mt-3 space-y-3">{(attendanceQ.data??[]).map(x=><div key={x.id} className="rounded-lg bg-muted/40 p-3"><div className="flex flex-wrap justify-between gap-2 text-sm"><b>Employee #{x.employee_id} · {x.work_date}</b><span className="capitalize">{x.status.replaceAll("_"," ")}</span></div><p className="mt-1 text-xs text-muted-foreground">{new Date(x.clock_in).toLocaleTimeString()} – {new Date(x.clock_out).toLocaleTimeString()} · {x.worked_minutes} minutes worked · {x.overtime_minutes} overtime</p>{x.status==="pending_approval"&&<div className="mt-2 grid gap-2 sm:grid-cols-[1fr_auto_auto]"><input aria-label={`Decision note for attendance ${x.id}`} value={decisionNotes[`attendance:${x.id}`]??""} onChange={e=>setDecisionNotes(v=>({...v,[`attendance:${x.id}`]:e.target.value}))} placeholder="Decision note" className={inputClass}/><Button size="sm" disabled={busy} onClick={()=>void decide("attendance",x.id,"approved")}>Approve</Button><Button size="sm" variant="outline" disabled={busy} onClick={()=>void decide("attendance",x.id,"rejected")}>Reject</Button></div>}</div>)}</div>}</div>
      </div>
      <p className="text-xs text-muted-foreground">Payroll preparation, approval, statutory remittance and payment remain separate maker-checker workflows. Statutory rates must be based on current official evidence and independently approved; this page does not invent payroll rates or file returns with KRA, NSSF or SHA.</p>
    </div></Section>
  </SiteLayout>;
}
const inputClass="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm";
function Field({label,children}:{label:string;children:React.ReactNode}){return <label className="block text-sm">{label}{children}</label>}
function Metric({label,value}:{label:string;value:number}){return <div className="rounded-xl border bg-card p-4"><p className="text-xs text-muted-foreground">{label}</p><p className="mt-1 text-2xl font-semibold tabular-nums">{value}</p></div>}
function Loading(){return <p className="mt-3 text-sm text-muted-foreground">Loading live records…</p>}
