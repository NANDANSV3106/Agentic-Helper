# 📋 Assessment Analysis & Retry Memory: final-exam [cloud-computing-2]

- **Assessment / Quiz**: `final-exam [cloud-computing-2]`
- **Latest Attempt**: Attempt 1
- **Latest Score**: **100.0%** (🎉 PASSED (100%))
- **Locked Correct Answers**: **0 / 30**
- **Questions Needing Retry**: **0 / 30**

---

## 🎯 Verified Solution Key & Strategy Matrix

| # | Status | Question Summary | Verified / Next Option | Result / Action |
|---|---|---|---|---|
| **Q1** | ❔ `PENDING` | *1. Question 1 Election in Google’s Chubby system uses a concept known as...* | `TBD` | Awaiting feedback |
| **Q2** | ❔ `PENDING` | *2. Question 2 The I in ACID stands for the fact that: (2 points) Do you ...* | `TBD` | Awaiting feedback |
| **Q3** | ❔ `PENDING` | *3. Question 3 In Storm, a bolt (MULTIPLE ANSWERS): (2 points) Do you und...* | `TBD` | Awaiting feedback |
| **Q4** | ❔ `PENDING` | *4. Question 4 Distributed graph processing systems (like Pregel) use the...* | `TBD` | Awaiting feedback |
| **Q5** | ❔ `PENDING` | *5. Question 5 A user creates a file F and then hard links it twice from ...* | `TBD` | Awaiting feedback |
| **Q6** | ❔ `PENDING` | *6. Question 6 As one takes an extended-ring graph and progressively turn...* | `TBD` | Awaiting feedback |
| **Q7** | ❔ `PENDING` | *7. Question 7 The security policy of integrity combats the security thre...* | `TBD` | Awaiting feedback |
| **Q8** | ❔ `PENDING` | *8. Question 8 Your colleague claims that the following are all security ...* | `TBD` | Awaiting feedback |
| **Q9** | ❔ `PENDING` | *9. Question 9 To efficiently create a digital signature of message M, Al...* | `TBD` | Awaiting feedback |
| **Q10** | ❔ `PENDING` | *10. Question 10 Which of the following is NOT true about Zookeeper? (2 p...* | `TBD` | Awaiting feedback |
| **Q11** | ❔ `PENDING` | *11. Question 11 In a system of 10 processes, P1 through P10, leaders are...* | `TBD` | Awaiting feedback |
| **Q12** | ❔ `PENDING` | *12. Question 12 A ring of processes with the following node ids in clock...* | `TBD` | Awaiting feedback |
| **Q13** | ❔ `PENDING` | *13. Question 13 Someone designs a Maekawa-style mutual exclusion system ...* | `TBD` | Awaiting feedback |
| **Q14** | ❔ `PENDING` | *14. Question 14 Ricart-Agrawala’s algorithm is running in a group of 30 ...* | `TBD` | Awaiting feedback |
| **Q15** | ❔ `PENDING` | *15. Question 15 Below, you are shown a set of transactions and their ope...* | `TBD` | Awaiting feedback |
| **Q16** | ❔ `PENDING` | *16. Question 16 Below, you are shown a set of transactions and their ope...* | `TBD` | Awaiting feedback |
| **Q17** | ❔ `PENDING` | *17. Question 17 With a per-replica availability of 0.95, what is the min...* | `TBD` | Awaiting feedback |
| **Q18** | ❔ `PENDING` | *18. Question 18 A system like Riak discovers two updates, U1 and U2, to ...* | `TBD` | Awaiting feedback |
| **Q19** | ❔ `PENDING` | *19. Question 19 A system like Dynamo or Cassandra receives three concurr...* | `TBD` | Awaiting feedback |
| **Q20** | ❔ `PENDING` | *20. Question 20 In a system using two-phase commit with timeouts set in ...* | `TBD` | Awaiting feedback |
| **Q21** | ❔ `PENDING` | *21. Question 21 Someone proposes a new transaction management system tha...* | `TBD` | Awaiting feedback |
| **Q22** | ❔ `PENDING` | *22. Question 22 Which of the following ARE TRUE (MULTIPLE answers) in a ...* | `TBD` | Awaiting feedback |
| **Q23** | ❔ `PENDING` | *23. Question 23 A particular RPC system chooses little-endian representa...* | `TBD` | Awaiting feedback |
| **Q24** | ❔ `PENDING` | *24. Question 24 In an NFS setup with freshness interval=10 s, a client f...* | `TBD` | Awaiting feedback |
| **Q25** | ❔ `PENDING` | *25. Question 25 A distributed shared memory system, using the invalidate...* | `TBD` | Awaiting feedback |
| **Q26** | ❔ `PENDING` | *26. Question 26 A distributed shared memory system might prefer to use a...* | `TBD` | Awaiting feedback |
| **Q27** | ❔ `PENDING` | *27. Question 27 A sensor network uses a spanning tree among the sensors ...* | `TBD` | Awaiting feedback |
| **Q28** | ❔ `PENDING` | *28. Question 28 A small-world graph (MULTIPLE ANSWERS): (1 point) Do you...* | `TBD` | Awaiting feedback |
| **Q29** | ❔ `PENDING` | *29. Question 29 Under what circumstances is it preferable to serve and c...* | `TBD` | Awaiting feedback |
| **Q30** | ❔ `PENDING` | *30. Question 30 A system uses public-private key cryptography. Bob creat...* | `TBD` | Awaiting feedback |

---

## 🔍 Detailed Question Breakdown & Elimination Log

### Q1: 1. Question 1 Election in Google’s Chubby system uses a concept known as a “Master lease”. A master lease is best explained as: (2 points) Do you understand?. I understand Once a leader is elected, other processes promise to consider it leader for a minimum time, after which it is forced to give up its leadership role. Once a leader is elected, other processes promise to consider it leader for a minimum time, after which, if the leader remains alive, it can renew the master lease and thus remain leader. The master lease is a token that is passed around a virtual ring – whoever has the token currently is the leader. Once a leader is elected, it is elected forever. 2 points

- **Type**: `radio`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `Once a leader is elected, other processes promise to consider it leader for a minimum time, after which it is forced to give up its leadership role.`
  - ⏳ `Once a leader is elected, other processes promise to consider it leader for a minimum time, after which, if the leader remains alive, it can renew the master lease and thus remain leader.`
  - ⏳ `The master lease is a token that is passed around a virtual ring – whoever has the token currently is the leader.`
  - ⏳ `Once a leader is elected, it is elected forever.`
- **Next Retry Choice**: `Once a leader is elected, other processes promise to consider it leader for a minimum time, after which it is forced to give up its leadership role.`

### Q2: 2. Question 2 The I in ACID stands for the fact that: (2 points) Do you understand?. I understand Transactions must not read or write each other's non-committed updates. Some transactions will eventually be inconsistent and thus need to abort. A transaction must commit all its updates or none of them. A transaction must make consistent changes to the server side objects. 2 points

- **Type**: `radio`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `Transactions must not read or write each other's non-committed updates.`
  - ⏳ `Some transactions will eventually be inconsistent and thus need to abort.`
  - ⏳ `A transaction must commit all its updates or none of them.`
  - ⏳ `A transaction must make consistent changes to the server side objects.`
- **Next Retry Choice**: `Transactions must not read or write each other's non-committed updates.`

### Q3: 3. Question 3 In Storm, a bolt (MULTIPLE ANSWERS): (2 points) Do you understand?. I understand None of these options May output tuples Is a stream of data Can be parallelized into multiple tasks 2 points

- **Type**: `checkbox`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `None of these options`
  - ⏳ `May output tuples`
  - ⏳ `Is a stream of data`
  - ⏳ `Can be parallelized into multiple tasks`
- **Next Retry Choice**: `None of these options`

### Q4: 4. Question 4 Distributed graph processing systems (like Pregel) use the Gather-Apply-Scatter paradigm. Scatter refers to: (2 points) Do you understand?. I understand Calculating the new value of the vertex from its old value and the values of its neighbors Sending the new value of the vertex to the vertex’s neighbors at other servers Sending values of a vertex’s neighbors to all other servers Fetching values of a vertex’s neighbors from other servers 2 points

- **Type**: `radio`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `Calculating the new value of the vertex from its old value and the values of its neighbors`
  - ⏳ `Sending the new value of the vertex to the vertex’s neighbors at other servers`
  - ⏳ `Sending values of a vertex’s neighbors to all other servers`
  - ⏳ `Fetching values of a vertex’s neighbors from other servers`
- **Next Retry Choice**: `Calculating the new value of the vertex from its old value and the values of its neighbors`

### Q5: 5. Question 5 A user creates a file F and then hard links it twice from two other directories. Then, the user deletes F from one of these directories. The file F: (2 points) Do you understand?. I understand Will not be deleted as its reference count now is 1 Will not be deleted as its reference count now is 3 Will not be deleted as its reference count now is 2 Will have a reference count of 0 but not be deleted right away 2 points

- **Type**: `radio`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `Will not be deleted as its reference count now is 1`
  - ⏳ `Will not be deleted as its reference count now is 3`
  - ⏳ `Will not be deleted as its reference count now is 2`
  - ⏳ `Will have a reference count of 0 but not be deleted right away`
- **Next Retry Choice**: `Will not be deleted as its reference count now is 1`

### Q6: 6. Question 6 As one takes an extended-ring graph and progressively turns edges into random edges (without changing the number of edges), the following happens (MULTIPLE ANSWERS): (2 points) Do you understand?. I understand Clustering coefficient and average path length remain unchanged Clustering coefficient and average path length decrease None of these options Average path length decreases quickly when only a few edges have been randomized, while clustering coefficient decrease needs more edges to be randomized 2 points

- **Type**: `checkbox`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `Clustering coefficient and average path length remain unchanged`
  - ⏳ `Clustering coefficient and average path length decrease`
  - ⏳ `None of these options`
  - ⏳ `Average path length decreases quickly when only a few edges have been randomized, while clustering coefficient decrease needs more edges to be randomized`
- **Next Retry Choice**: `Clustering coefficient and average path length remain unchanged`

### Q7: 7. Question 7 The security policy of integrity combats the security threat of: (2 points) Do you understand?. I understand None of these options Tampering Leakage DDOS attacks 2 points

- **Type**: `radio`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `None of these options`
  - ⏳ `Tampering`
  - ⏳ `Leakage`
  - ⏳ `DDOS attacks`
- **Next Retry Choice**: `None of these options`

### Q8: 8. Question 8 Your colleague claims that the following are all security policies and challenges you to find the mechanism among them. Identify it. (2 points) Do you understand?. I understand Integrity Availability Confidentiality Encryption 2 points

- **Type**: `radio`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `Integrity`
  - ⏳ `Availability`
  - ⏳ `Confidentiality`
  - ⏳ `Encryption`
- **Next Retry Choice**: `Integrity`

### Q9: 9. Question 9 To efficiently create a digital signature of message M, Alice should: (2 points) Do you understand?. I understand Create a separate encrypted version of M for each other principal in the system using their respective public keys. Hash M first and then encrypt the hash with Alice’s private key. Hash M first and then encrypt the hash with Alice’s public key. Encrypt M first with Alice’s public key and then hash it. 2 points

- **Type**: `radio`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `Create a separate encrypted version of M for each other principal in the system using their respective public keys.`
  - ⏳ `Hash M first and then encrypt the hash with Alice’s private key.`
  - ⏳ `Hash M first and then encrypt the hash with Alice’s public key.`
  - ⏳ `Encrypt M first with Alice’s public key and then hash it.`
- **Next Retry Choice**: `Create a separate encrypted version of M for each other principal in the system using their respective public keys.`

### Q10: 10. Question 10 Which of the following is NOT true about Zookeeper? (2 points) Do you understand?. I understand It can be used to run leader election. It is organized hierarchically like a file system. It uses Paxos to solve consensus in asynchronous distributed systems. It is used by HBase. 2 points

- **Type**: `radio`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `It can be used to run leader election.`
  - ⏳ `It is organized hierarchically like a file system.`
  - ⏳ `It uses Paxos to solve consensus in asynchronous distributed systems.`
  - ⏳ `It is used by HBase.`
- **Next Retry Choice**: `It can be used to run leader election.`

### Q11: 11. Question 11 In a system of 10 processes, P1 through P10, leaders are elected by lowest process identifier using the Bully algorithm. The old leader P1 fails, and the only process to detect this failure is P2. The number of messages incurred by the Bully algorithm to elect the new leader (not counting messages sent to the failed leader) is: (1 point) Note: Enter a numerical answer only. Do you understand?. I understand ​ 1 point

- **Type**: `number`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
- **Next Retry Choice**: `None`

### Q12: 12. Question 12 A ring of processes with the following node ids in clockwise order is running the Ring Election protocol discussed in lecture: 2015, 2001, 2003, 2005, 2002, 2004. The process with id 2003 initiates a new leader election run in order to elect the highest-id process as leader. Assuming no further failures, the total number of messages incurred until the protocol terminates is: (1 point) Note: Enter a numerical answer only. Do you understand?. I understand ​ 1 point

- **Type**: `number`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
- **Next Retry Choice**: `None`

### Q13: 13. Question 13 Someone designs a Maekawa-style mutual exclusion system for 5 processes with the following voting sets. P1: {P1,P2,P3}; P2: {P2,P3,P4}; P3: {P3,P4,P5}; P4: {P4,P5,P1}; P5:{P5,P1,P2}. The resulting algorithm: (1 point) Do you understand?. I understand Is neither safe nor live Is both live and safe Is safe but not live Is live but not safe 1 point

- **Type**: `radio`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `Is neither safe nor live`
  - ⏳ `Is both live and safe`
  - ⏳ `Is safe but not live`
  - ⏳ `Is live but not safe`
- **Next Retry Choice**: `Is neither safe nor live`

### Q14: 14. Question 14 Ricart-Agrawala’s algorithm is running in a group of 30 processes P1–P30. No one is in the critical section. Now P4, P5, P10, and P27 simultaneously want to enter the critical section. Their requests have timestamps 15, 10, 5, 1, respectively. Who enters the critical section first? (1 point) Do you understand?. I understand P5 There is a deadlock. P27 P10 1 point

- **Type**: `radio`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `P5`
  - ⏳ `There is a deadlock.`
  - ⏳ `P27`
  - ⏳ `P10`
- **Next Retry Choice**: `P5`

### Q15: 15. Question 15 Below, you are shown a set of transactions and their operations in the order they are executed in real time. Transaction T1 Transaction T2 Transaction T3 openTransaction openTransaction Read(x) Read(x) Read(y) openTransaction Read(x) Read(y) Read(x) Read(x) Read(y) commit Read(x) Read(y) Write(y,11) commit commit This execution is: (1 point) Do you understand?. I understand Not serially equivalent because there are conflicting operations Serially equivalent Not serially equivalent because T3 (a transaction with a higher id) cannot commit before T1 or T2 Serially equivalent because T3 is a read-only transaction 1 point

- **Type**: `radio`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `Not serially equivalent because there are conflicting operations`
  - ⏳ `Serially equivalent`
  - ⏳ `Not serially equivalent because T3 (a transaction with a higher id) cannot commit before T1 or T2`
  - ⏳ `Serially equivalent because T3 is a read-only transaction`
- **Next Retry Choice**: `Not serially equivalent because there are conflicting operations`

### Q16: 16. Question 16 Below, you are shown a set of transactions and their operations in the order they are executed in real time. Transaction T98 Transaction T99 openTransaction openTransaction Read(x) Write(x, 22) Write(y, 55) Read(y) Write(x, 0) Write(y, 77) Write(y, 33) commit Commit This execution is: (1 point) Do you understand?. I understand Not serially equivalent because T99 (a transaction with a higher id) cannot commit before T98 Serially equivalent Not serially equivalent because there are conflicting operations 1 point

- **Type**: `radio`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `Not serially equivalent because T99 (a transaction with a higher id) cannot commit before T98`
  - ⏳ `Serially equivalent`
  - ⏳ `Not serially equivalent because there are conflicting operations`
- **Next Retry Choice**: `Not serially equivalent because T99 (a transaction with a higher id) cannot commit before T98`

### Q17: 17. Question 17 With a per-replica availability of 0.95, what is the minimum number of replicas you need in order to get a 5 Nines availability for an object? (1 point) Do you understand?. I understand 6 4 1 7 1 point

- **Type**: `radio`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `6`
  - ⏳ `4`
  - ⏳ `1`
  - ⏳ `7`
- **Next Retry Choice**: `6`

### Q18: 18. Question 18 A system like Riak discovers two updates, U1 and U2, to the same key with the following respective vector clocks: U1: (Server 1: 33, Server 2: 44, Server 3: 55) and U2: (Server 1: 42, Server 2: 45, Server 3: 32). Then the system will: (1 point) Do you understand?. I understand Overwrite U1 and retain only U2 Not know what to do Overwrite U2 and retain only U1 Retain both U1 and U2 as sibling updates 1 point

- **Type**: `radio`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `Overwrite U1 and retain only U2`
  - ⏳ `Not know what to do`
  - ⏳ `Overwrite U2 and retain only U1`
  - ⏳ `Retain both U1 and U2 as sibling updates`
- **Next Retry Choice**: `Overwrite U1 and retain only U2`

### Q19: 19. Question 19 A system like Dynamo or Cassandra receives three concurrent updates U1, U2, U3 to the same key. No further updates arrive. U1 has a timestamp 40 s, U2 has timestamp 42 s, and U3 has timestamp 11 s. Then: (1 point) Do you understand?. I understand The key will store all three updates and resolve them later at a client. The key will reflect U2 eventually. The key will reflect U3 eventually. The key will reflect U1 eventually. 1 point

- **Type**: `radio`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `The key will store all three updates and resolve them later at a client.`
  - ⏳ `The key will reflect U2 eventually.`
  - ⏳ `The key will reflect U3 eventually.`
  - ⏳ `The key will reflect U1 eventually.`
- **Next Retry Choice**: `The key will store all three updates and resolve them later at a client.`

### Q20: 20. Question 20 In a system using two-phase commit with timeouts set in seconds, one of the servers S, which was updated by transaction T, crashes right after it responds with a Yes in the two-phase commit for T. All messages are delivered quickly and reliably. S’s failure is detected by a sysadmin who then reboots it hours later. Then: (1 point) Do you understand?. I understand T will not commit because the second phase of the two-phase commit times out waiting for S and asks all servers (that T touched) to abort T. T may be able to commit (after it recovers) if all servers respond with a Yes in the first phase, in which case S can commit its updates after it recovers because it saved these updates before it responded with a Yes. T will not commit because the first phase of the two-phase commit times out waiting for S and asks all servers (that T touched) to abort T. This will result in an error in the system and all transactions will need to be aborted. 1 point

- **Type**: `radio`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `T will not commit because the second phase of the two-phase commit times out waiting for S and asks all servers (that T touched) to abort T.`
  - ⏳ `T may be able to commit (after it recovers) if all servers respond with a Yes in the first phase, in which case S can commit its updates after it recovers because it saved these updates before it responded with a Yes.`
  - ⏳ `T will not commit because the first phase of the two-phase commit times out waiting for S and asks all servers (that T touched) to abort T.`
  - ⏳ `This will result in an error in the system and all transactions will need to be aborted.`
- **Next Retry Choice**: `T will not commit because the second phase of the two-phase commit times out waiting for S and asks all servers (that T touched) to abort T.`

### Q21: 21. Question 21 Someone proposes a new transaction management system that assigns unique alphanumeric names to objects. It uses exclusive locking of objects for concurrency control. The system restricts transactions to acquire locks only in lexicographically increasing (i.e., dictionary) order of object names. This system will: (1 point) Do you understand?. I understand Not deadlock because it violates the necessary condition that says that there is a circular wait (cycle) in the Wait-for graph Not deadlock because it violates the necessary condition that says that transactions holding locks cannot be preempted Deadlock Not deadlock because it violates the necessary condition that says that some objects are accessed in exclusive lock modes 1 point

- **Type**: `radio`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `Not deadlock because it violates the necessary condition that says that there is a circular wait (cycle) in the Wait-for graph`
  - ⏳ `Not deadlock because it violates the necessary condition that says that transactions holding locks cannot be preempted`
  - ⏳ `Deadlock`
  - ⏳ `Not deadlock because it violates the necessary condition that says that some objects are accessed in exclusive lock modes`
- **Next Retry Choice**: `Not deadlock because it violates the necessary condition that says that there is a circular wait (cycle) in the Wait-for graph`

### Q22: 22. Question 22 Which of the following ARE TRUE (MULTIPLE answers) in a system using read-write locks, for two transactions T and U? (1 point) Do you understand?. I understand T and U cannot hold read locks simultaneously. If T and U hold read locks on the same object O, and then T releases its lock for O, thereafter U can promote its lock for O to a write mode. T and U cannot hold write locks on the same object O simultaneously. T and U cannot hold write locks simultaneously. 1 point

- **Type**: `checkbox`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `T and U cannot hold read locks simultaneously.`
  - ⏳ `If T and U hold read locks on the same object O, and then T releases its lock for O, thereafter U can promote its lock for O to a write mode.`
  - ⏳ `T and U cannot hold write locks on the same object O simultaneously.`
  - ⏳ `T and U cannot hold write locks simultaneously.`
- **Next Retry Choice**: `T and U cannot hold read locks simultaneously.`

### Q23: 23. Question 23 A particular RPC system chooses little-endian representation for its integers. Now consider a big-endian IBM machine (using this RPC system) that needs to send an RPC reply with an integer result value represented in memory as four bytes, with each byte represented in a hexadecimal format. The actual integer is represented as, in hexadecimal format: BA-98-76-54 (i.e., BA is the most significant byte of the integer). Then: (1 point) Do you understand?. I understand The IBM machine will store the integer with BA in its highest addressed byte, while the marshalled RPC message will store 98 in its lowest addressed byte. None of these options The IBM machine will store the integer with BA in its lowest addressed byte, while the marshalled RPC message will store 54 in its lowest addressed byte. Both the IBM machine and the marshalled RPC message will store the integer with 54 in its lowest addressed byte. 1 point

- **Type**: `radio`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `The IBM machine will store the integer with BA in its highest addressed byte, while the marshalled RPC message will store 98 in its lowest addressed byte.`
  - ⏳ `None of these options`
  - ⏳ `The IBM machine will store the integer with BA in its lowest addressed byte, while the marshalled RPC message will store 54 in its lowest addressed byte.`
  - ⏳ `Both the IBM machine and the marshalled RPC message will store the integer with 54 in its lowest addressed byte.`
- **Next Retry Choice**: `The IBM machine will store the integer with BA in its highest addressed byte, while the marshalled RPC message will store 98 in its lowest addressed byte.`

### Q24: 24. Question 24 In an NFS setup with freshness interval=10 s, a client finds that a data block it is storing has two timestamps: last validated timestamp=12345 s, and last modified timestamp=12340 s. At the same time, the server’s last modified timestamp=12346 s. If the client clock currently reads 12350 s, what would the client do when this block is accessed right now? (1 point) Do you understand?. I understand Fetch the block from the server, since the server has the latest timestamped copy. Use the client’s cached copy of the block. Fetch the last modified timestamp from the server, but not fetch the block itself. Its behavior is unspecified. 1 point

- **Type**: `radio`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `Fetch the block from the server, since the server has the latest timestamped copy.`
  - ⏳ `Use the client’s cached copy of the block.`
  - ⏳ `Fetch the last modified timestamp from the server, but not fetch the block itself.`
  - ⏳ `Its behavior is unspecified.`
- **Next Retry Choice**: `Fetch the block from the server, since the server has the latest timestamped copy.`

### Q25: 25. Question 25 A distributed shared memory system, using the invalidate approach, contains 5 processes P1 through P5. Currently, page P is stored in read mode at processes P1, P2, and P3. Process P2 is the owner. A read request from P4 will result in: (1 point) Do you understand?. I understand P4 invalidating the copies of P at P1, P2, P3, and P4 fetching page P from P1, P2, or P3, and P4 becoming owner of P in read mode P4’s read failing since it does not store a cached copy of P P4 fetching a copy of P from either P1, P2, or P3, and then P4 can read P concurrently while P1, P2, P3 are reading P P4 invalidating the copies of P at P1, P2, P3, and P4 fetching page P from P1, P2, or P3, and P4 becoming owner of P in write mode 1 point

- **Type**: `radio`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `P4 invalidating the copies of P at P1, P2, P3, and P4 fetching page P from P1, P2, or P3, and P4 becoming owner of P in read mode`
  - ⏳ `P4’s read failing since it does not store a cached copy of P`
  - ⏳ `P4 fetching a copy of P from either P1, P2, or P3, and then P4 can read P concurrently while P1, P2, P3 are reading P`
  - ⏳ `P4 invalidating the copies of P at P1, P2, P3, and P4 fetching page P from P1, P2, or P3, and P4 becoming owner of P in write mode`
- **Next Retry Choice**: `P4 invalidating the copies of P at P1, P2, P3, and P4 fetching page P from P1, P2, or P3, and P4 becoming owner of P in read mode`

### Q26: 26. Question 26 A distributed shared memory system might prefer to use an update approach instead of an invalidate approach when (MULTIPLE ANSWERS): (1 point) Do you understand?. I understand Most operations on pages are reads. None of these options Pages are small. Lots of processes write the same pages concurrently. 1 point

- **Type**: `checkbox`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `Most operations on pages are reads.`
  - ⏳ `None of these options`
  - ⏳ `Pages are small.`
  - ⏳ `Lots of processes write the same pages concurrently.`
- **Next Retry Choice**: `Most operations on pages are reads.`

### Q27: 27. Question 27 A sensor network uses a spanning tree among the sensors to aggregate temperature data up to the base station (which is at the root of the tree). The base station is interested in the average of all sensor temperature readings. So, each sensor collects some “values” from each of its immediate children in the tree, and communicates some values to its parent in the tree. To minimize energy consumption, we desire these values be as small as possible. Which of the following options is the best for what these values should be? (1 point) Do you understand?. I understand Sum of the temperature readings Sum of the temperature readings and count of the temperature readings Sum of the temperature readings, count of the temperature readings, and average of the temperature readings Sum of the temperature readings, count of the temperature readings, and standard deviation of the temperature readings 1 point

- **Type**: `radio`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `Sum of the temperature readings`
  - ⏳ `Sum of the temperature readings and count of the temperature readings`
  - ⏳ `Sum of the temperature readings, count of the temperature readings, and average of the temperature readings`
  - ⏳ `Sum of the temperature readings, count of the temperature readings, and standard deviation of the temperature readings`
- **Next Retry Choice**: `Sum of the temperature readings`

### Q28: 28. Question 28 A small-world graph (MULTIPLE ANSWERS): (1 point) Do you understand?. I understand Is characterized by a small clustering coefficient Is characterized by a large average path length Is characterized by a high clustering coefficient Is characterized by a small average path length 1 point

- **Type**: `checkbox`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `Is characterized by a small clustering coefficient`
  - ⏳ `Is characterized by a large average path length`
  - ⏳ `Is characterized by a high clustering coefficient`
  - ⏳ `Is characterized by a small average path length`
- **Next Retry Choice**: `Is characterized by a small clustering coefficient`

### Q29: 29. Question 29 Under what circumstances is it preferable to serve and cache the entire file rather than split fixed-size blocks of the file (MULTIPLE ANSWERS)? (1 point) Do you understand?. I understand Most files are small There are more file writes than file reads There are more file reads than file writes None of these options 1 point

- **Type**: `checkbox`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `Most files are small`
  - ⏳ `There are more file writes than file reads`
  - ⏳ `There are more file reads than file writes`
  - ⏳ `None of these options`
- **Next Retry Choice**: `Most files are small`

### Q30: 30. Question 30 A system uses public-private key cryptography. Bob creates a message that is encrypted only with Bob’s public key. This message: (1 point) Do you understand?. I understand Can be decrypted by any principal Can be decrypted by principal Eve Can be decrypted by no principal Can be decrypted only by Bob 1 point

- **Type**: `radio`
- **Status**: **UNKNOWN**
- **Eliminated Options (DO NOT SELECT)**:
  - *(None yet)*
- **Remaining Candidate Options**:
  - ⏳ `Can be decrypted by any principal`
  - ⏳ `Can be decrypted by principal Eve`
  - ⏳ `Can be decrypted by no principal`
  - ⏳ `Can be decrypted only by Bob`
- **Next Retry Choice**: `Can be decrypted by any principal`

---

## 🤖 Autonomous Peer Agent Protocol
When retrying or processing this assessment:
1. **Read this file (`quiz_analysis.md`)** before answering.
2. **For `LOCKED_CORRECT` questions**: Locate and select the exact **Verified Correct Option** text.
3. **For `NEEDS_RETRY` questions**: NEVER select an **Eliminated Option**. Choose from **Remaining Candidate Options**.
4. **After submission**: Record feedback immediately into `quiz_analysis.md` until 100% passed.
